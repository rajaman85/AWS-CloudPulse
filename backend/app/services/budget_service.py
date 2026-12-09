"""Tenant-isolated AWS Budgets & billing alert monitoring service."""

import json
import logging
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import BudgetAlertRecord, User
from app.schemas.budgets import BudgetAlertThreshold, BudgetItemOut, BudgetsResponse
from app.services.aws_client import (
    ConnectionAccessDeniedError,
    classify_aws_error,
    get_customer_context,
    utcnow,
    utcnow_iso,
)
from app.services.cost_explorer_service import get_cost_analysis


logger = logging.getLogger("cloudpulse.budgets")


def get_budgets_status(
    db: Session,
    user: User,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> BudgetsResponse:
    """Fetch live AWS Budgets strictly from the customer's assumed IAM role."""
    try:
        ctx = get_customer_context(db, user, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return BudgetsResponse(
            status=status,
            data_origin="unavailable",
            configured_target_budget_usd=get_settings().monthly_budget_usd,
            actual_month_spend_usd=None,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
            budgets=[],
        )

    configured_target = ctx.connection.monthly_budget_usd or get_settings().monthly_budget_usd
    cost_summary = get_cost_analysis(db, user, granularity="MONTHLY", connection_id=ctx.connection.id, force_refresh=False)
    actual_month_spend = cost_summary.current_month_spend

    try:
        sts = ctx.client("sts", region_override="us-east-1")
        account_id = sts.get_caller_identity()["Account"]

        budgets_client = ctx.client("budgets", region_override="us-east-1")
        resp = budgets_client.describe_budgets(AccountId=account_id)
        raw_budgets = resp.get("Budgets", [])

        db.query(BudgetAlertRecord).filter(
            BudgetAlertRecord.user_id == user.id,
            BudgetAlertRecord.aws_connection_id == ctx.connection.id,
        ).delete(synchronize_session=False)

        items: List[BudgetItemOut] = []
        now = utcnow()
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
                    triggered = util_pct is not None and util_pct >= thresh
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

            item = BudgetItemOut(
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
            items.append(item)

            db.add(
                BudgetAlertRecord(
                    user_id=user.id,
                    aws_connection_id=ctx.connection.id,
                    budget_name=bname,
                    budget_details=json.dumps(item.model_dump(exclude={"alerts"}), default=str),
                    alert_details=json.dumps([a.model_dump() for a in item.alerts], default=str),
                    last_updated=now,
                )
            )
        db.commit()

        status = "ok" if items else "empty"
        message = (
            f"Retrieved {len(items)} AWS Budget(s) from your connected AWS account."
            if items
            else "No AWS Budgets exist in your connected AWS account yet."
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
                "Your customer IAM role needs 'budgets:ViewBudget' and 'budgets:DescribeNotificationsForBudget' to read AWS Budgets. "
                + msg
            )
        logger.warning("Budgets query failed for user=%s (%s): %s", user.id, code, msg)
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
