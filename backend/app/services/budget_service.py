"""AWS Budgets & billing alert monitoring service."""

import logging
from typing import List, Optional

from sqlalchemy.orm import Session

from app.schemas.budgets import BudgetAlertThreshold, BudgetItemOut, BudgetsResponse
from app.services.aws_client import (
    classify_aws_error,
    get_active_budget_target,
    get_aws_client,
    utcnow_iso,
)
from app.services.cost_explorer_service import get_cost_analysis


logger = logging.getLogger("cloudpulse.budgets")


def get_budgets_status(db: Session, force_refresh: bool = False) -> BudgetsResponse:
    """Fetch live AWS Budgets (if permitted) alongside current month Cost Explorer spend."""
    configured_target = get_active_budget_target(db)

    # Get actual current month spend via cached Cost Explorer query
    cost_summary = get_cost_analysis(db, granularity="MONTHLY", force_refresh=False)
    actual_month_spend = cost_summary.current_month_spend

    try:
        sts = get_aws_client("sts", region="us-east-1")
        account_id = sts.get_caller_identity()["Account"]

        budgets_client = get_aws_client("budgets", region="us-east-1")
        resp = budgets_client.describe_budgets(AccountId=account_id)
        raw_budgets = resp.get("Budgets", [])

        items: List[BudgetItemOut] = []
        for b in raw_budgets:
            bname = b["BudgetName"]
            limit_amt = float(b.get("BudgetLimit", {}).get("Amount", 0.0))
            calc = b.get("CalculatedSpend", {})
            actual = calc.get("ActualSpend", {}).get("Amount")
            forecast = calc.get("ForecastedSpend", {}).get("Amount")
            actual_val = round(float(actual), 4) if actual is not None else actual_month_spend
            forecast_val = round(float(forecast), 4) if forecast is not None else None
            util_pct = round((actual_val / limit_amt) * 100.0, 2) if (actual_val is not None and limit_amt > 0) else None
            remaining = round(limit_amt - actual_val, 4) if actual_val is not None else None

            alerts: List[BudgetAlertThreshold] = []
            try:
                notif_resp = budgets_client.describe_notifications_for_budget(AccountId=account_id, BudgetName=bname)
                for n in notif_resp.get("Notifications", []):
                    thresh = float(n.get("Threshold", 0.0))
                    thresh_usd = round((thresh / 100.0) * limit_amt, 2) if limit_amt > 0 else None
                    triggered = (util_pct is not None and util_pct >= thresh)
                    alerts.append(
                        BudgetAlertThreshold(
                            threshold_pct=thresh,
                            notification_type=n.get("NotificationType", "ACTUAL"),
                            threshold_usd=thresh_usd,
                            triggered=triggered,
                        )
                    )
            except Exception:
                pass

            items.append(
                BudgetItemOut(
                    budget_name=bname,
                    budget_type=b.get("BudgetType", "COST"),
                    time_unit=b.get("TimeUnit", "MONTHLY"),
                    limit_amount_usd=limit_amt,
                    actual_spend_usd=actual_val,
                    forecasted_spend_usd=forecast_val,
                    utilization_pct=util_pct,
                    remaining_usd=remaining,
                    alerts=sorted(alerts, key=lambda a: a.threshold_pct),
                )
            )

        status = "ok" if items else "empty"
        message = (
            f"Retrieved {len(items)} AWS Budget(s) from AWS Budgets API."
            if items
            else "No AWS Budgets exist in the account yet. Configure a monthly budget in AWS Billing Console."
        )
        return BudgetsResponse(
            status=status,
            data_origin="aws_live",
            configured_target_budget_usd=configured_target,
            actual_month_spend_usd=actual_month_spend,
            retrieved_at=utcnow_iso(),
            message=message,
            budgets=items,
        )

    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        if code in {"AccessDeniedException", "AccessDenied"}:
            msg = (
                "IAM permission 'budgets:ViewBudget' (and 'budgets:DescribeNotificationsForBudget') is required to read live AWS Budgets. "
                + msg
            )
        logger.warning("Budgets query failed (%s): %s", code, msg)
        return BudgetsResponse(
            status=status,
            data_origin="unavailable",
            configured_target_budget_usd=configured_target,
            actual_month_spend_usd=actual_month_spend,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            budgets=[],
        )
