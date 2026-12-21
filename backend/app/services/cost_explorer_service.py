"""Tenant-isolated AWS Cost Explorer integration service with SQLite TTL caching."""

from datetime import date, timedelta
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import CostCache, User
from app.schemas.costs import (
    CostAnalysisResponse,
    CostTrendPoint,
    RegionCostBreakdown,
    ServiceCostBreakdown,
)
from app.services.aws_client import (
    ConnectionAccessDeniedError,
    classify_aws_error,
    clear_tenant_cache,
    get_cached_payload,
    get_customer_context,
    set_cached_payload,
    utcnow,
    utcnow_iso,
)


logger = logging.getLogger("cloudpulse.costs")


def _default_date_window(granularity: str) -> tuple[str, str]:
    today = date.today()
    end = (today + timedelta(days=1)).isoformat()
    if granularity == "MONTHLY":
        first_this_month = today.replace(day=1)
        start_month = (first_this_month - timedelta(days=150)).replace(day=1)
        return start_month.isoformat(), end
    start = (today - timedelta(days=29)).isoformat()
    return start, end


def _build_ce_filter(service_filter: Optional[str], region_filter: Optional[str]) -> Optional[Dict[str, Any]]:
    clauses: List[Dict[str, Any]] = []
    if service_filter and service_filter.upper() != "ALL":
        clauses.append({"Dimensions": {"Key": "SERVICE", "Values": [service_filter]}})
    if region_filter and region_filter.upper() != "ALL":
        clauses.append({"Dimensions": {"Key": "REGION", "Values": [region_filter]}})
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"And": clauses}


def _merge_ce_filter(base_filter: Optional[Dict[str, Any]], extra: Dict[str, Any]) -> Dict[str, Any]:
    if not base_filter:
        return extra
    if "And" in base_filter:
        return {"And": [*base_filter["And"], extra]}
    return {"And": [base_filter, extra]}


NON_CREDIT_FILTER: Dict[str, Any] = {
    "Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}
}
KNOWN_RECORD_TYPES = {
    "Usage",
    "Credit",
    "Refund",
    "Tax",
    "Discount",
    "EdpDiscount",
    "PrivateRateDiscount",
    "SavingsPlanCoveredUsage",
    "SavingsPlanNegation",
    "SavingsPlanRecurringFee",
    "SavingsPlanUpfrontFee",
    "RIFee",
    "Fee",
    "Support",
}


def _persist_cost_trends(
    db: Session,
    user_id: int,
    connection_id: int,
    granularity: str,
    trends: List[CostTrendPoint],
) -> None:
    now = utcnow()
    for pt in trends:
        period_key = f"{pt.period_start}..{pt.period_end}|{granularity}"
        existing = (
            db.query(CostCache)
            .filter(
                CostCache.user_id == user_id,
                CostCache.aws_connection_id == connection_id,
                CostCache.period == period_key,
                CostCache.service == "TOTAL",
                CostCache.region == "ALL",
            )
            .first()
        )
        if existing:
            existing.amount = pt.amount
            existing.currency = pt.currency
            existing.last_updated = now
        else:
            db.add(
                CostCache(
                    user_id=user_id,
                    aws_connection_id=connection_id,
                    period=period_key,
                    service="TOTAL",
                    region="ALL",
                    amount=pt.amount,
                    currency=pt.currency,
                    cost_type="actual_billed",
                    last_updated=now,
                )
            )
    db.commit()


def get_cost_analysis(
    db: Session,
    user: User,
    granularity: str = "MONTHLY",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    service_filter: Optional[str] = None,
    region_filter: Optional[str] = None,
    connection_id: Optional[int] = None,
    force_refresh: bool = False,
) -> CostAnalysisResponse:
    """Query Cost Explorer strictly through the customer's assumed IAM role (never platform EC2 role)."""
    norm_granularity = "DAILY" if granularity.upper() == "DAILY" else "MONTHLY"
    default_start, default_end = _default_date_window(norm_granularity)
    s_date = start_date or default_start
    e_date = end_date or default_end

    try:
        ctx = get_customer_context(db, user, connection_id=connection_id)
    except ConnectionAccessDeniedError:
        raise
    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        return CostAnalysisResponse(
            status=status,
            data_origin="unavailable",
            granularity=norm_granularity,
            start_date=s_date,
            end_date=e_date,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
        )

    suffix = f"ce_v2:{norm_granularity}:{s_date}:{e_date}:{service_filter or 'ALL'}:{region_filter or 'ALL'}"
    if not force_refresh:
        cached = get_cached_payload(db, user.id, ctx.connection.id, suffix)
        if cached:
            cached["data_origin"] = "aws_cached"
            return CostAnalysisResponse(**cached)
    else:
        clear_tenant_cache(db, user.id, ctx.connection.id, suffix_prefix="ce_v2:")

    try:
        # Cost Explorer endpoint lives in us-east-1 globally
        ce = ctx.client("ce", region_override="us-east-1")
        ce_filter = _build_ce_filter(service_filter, region_filter)

        # Inspect RECORD_TYPE breakdown for MoM (prev_start..tomorrow) to distinguish Gross Usage vs AWS Credits vs Net Billed
        today = date.today()
        cur_start = today.replace(day=1)
        prev_start = (cur_start - timedelta(days=1)).replace(day=1)
        tomorrow = today + timedelta(days=1)

        mom_gross_cur: Optional[float] = None
        mom_gross_prev: Optional[float] = None
        mom_credit_cur: Optional[float] = None
        mom_credit_prev: Optional[float] = None
        has_credit_activity = False

        try:
            rec_resp = ce.get_cost_and_usage(
                TimePeriod={"Start": prev_start.isoformat(), "End": tomorrow.isoformat()},
                Granularity="MONTHLY",
                Metrics=["UnblendedCost"],
                GroupBy=[{"Type": "DIMENSION", "Key": "RECORD_TYPE"}],
            )
            recognized_any = False
            for r in rec_resp.get("ResultsByTime", []):
                p_start = r["TimePeriod"]["Start"]
                usage_sum = 0.0
                credit_sum = 0.0
                for grp in r.get("Groups", []):
                    rtype = grp["Keys"][0]
                    if rtype not in KNOWN_RECORD_TYPES:
                        continue
                    recognized_any = True
                    amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                    if rtype in {"Credit", "Refund"}:
                        credit_sum += amt
                    else:
                        usage_sum += amt
                if recognized_any:
                    if p_start == prev_start.isoformat():
                        mom_gross_prev = round(usage_sum, 4)
                        mom_credit_prev = round(abs(credit_sum), 4) if credit_sum < 0 else 0.0
                    elif p_start == cur_start.isoformat():
                        mom_gross_cur = round(usage_sum, 4)
                        mom_credit_cur = round(abs(credit_sum), 4) if credit_sum < 0 else 0.0
            if recognized_any and ((mom_credit_cur or 0.0) > 0 or (mom_credit_prev or 0.0) > 0):
                has_credit_activity = True
        except Exception as rec_exc:
            logger.debug("RECORD_TYPE lookup skipped/unavailable: %s", rec_exc)

        # Fetch net UnblendedCost series first (preserves standard Cost Explorer behavior)
        trend_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": norm_granularity,
            "Metrics": ["UnblendedCost"],
        }
        if ce_filter:
            trend_kwargs["Filter"] = ce_filter

        trend_resp = ce.get_cost_and_usage(**trend_kwargs)
        net_trends_map: Dict[str, float] = {}
        trends: List[CostTrendPoint] = []
        currency = "USD"
        for row in trend_resp.get("ResultsByTime", []):
            metric = row.get("Total", {}).get("UnblendedCost", {})
            net_amt = round(float(metric.get("Amount", 0.0)), 4)
            currency = metric.get("Unit", currency)
            net_trends_map[row["TimePeriod"]["Start"]] = net_amt
            trends.append(
                CostTrendPoint(
                    period_start=row["TimePeriod"]["Start"],
                    period_end=row["TimePeriod"]["End"],
                    amount=net_amt,
                    gross_amount=net_amt,
                    credit_amount=0.0,
                    net_amount=net_amt,
                    currency=currency,
                )
            )

        svc_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": "MONTHLY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        }
        if ce_filter:
            svc_kwargs["Filter"] = ce_filter
        svc_resp = ce.get_cost_and_usage(**svc_kwargs)

        svc_net_totals: Dict[str, float] = {}
        for row in svc_resp.get("ResultsByTime", []):
            for grp in row.get("Groups", []):
                svc_name = grp["Keys"][0]
                amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                svc_net_totals[svc_name] = svc_net_totals.get(svc_name, 0.0) + amt

        reg_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": "MONTHLY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "REGION"}],
        }
        if ce_filter:
            reg_kwargs["Filter"] = ce_filter
        reg_resp = ce.get_cost_and_usage(**reg_kwargs)

        reg_net_totals: Dict[str, float] = {}
        for row in reg_resp.get("ResultsByTime", []):
            for grp in row.get("Groups", []):
                reg_name = grp["Keys"][0] or "global"
                amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                reg_net_totals[reg_name] = reg_net_totals.get(reg_name, 0.0) + amt

        mom_resp = ce.get_cost_and_usage(
            TimePeriod={"Start": prev_start.isoformat(), "End": tomorrow.isoformat()},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
        )
        net_prev_month: Optional[float] = None
        net_cur_month: Optional[float] = None
        for r in mom_resp.get("ResultsByTime", []):
            p_start = r["TimePeriod"]["Start"]
            amt = round(float(r["Total"]["UnblendedCost"]["Amount"]), 4)
            if p_start == prev_start.isoformat():
                net_prev_month = amt
            elif p_start == cur_start.isoformat():
                net_cur_month = amt

        # If AWS Credits offset the account bill, also fetch Gross Usage (excluding Credit/Refund) so every service, region, and chart shows where credits were consumed!
        svc_gross_totals = dict(svc_net_totals)
        reg_gross_totals = dict(reg_net_totals)
        if has_credit_activity:
            gross_filter = _merge_ce_filter(ce_filter, NON_CREDIT_FILTER)

            g_trend_resp = ce.get_cost_and_usage(
                TimePeriod={"Start": s_date, "End": e_date},
                Granularity=norm_granularity,
                Metrics=["UnblendedCost"],
                Filter=gross_filter,
            )
            gross_trends_map: Dict[str, float] = {}
            for row in g_trend_resp.get("ResultsByTime", []):
                gross_trends_map[row["TimePeriod"]["Start"]] = round(
                    float(row.get("Total", {}).get("UnblendedCost", {}).get("Amount", 0.0)), 4
                )
            for pt in trends:
                g_amt = gross_trends_map.get(pt.period_start, pt.net_amount or 0.0)
                n_amt = pt.net_amount or 0.0
                c_amt = round(max(0.0, g_amt - n_amt), 4)
                pt.gross_amount = g_amt
                pt.credit_amount = c_amt
                pt.amount = g_amt  # Track gross usage burned (credits + out-of-pocket) in trend charts

            g_svc_resp = ce.get_cost_and_usage(
                TimePeriod={"Start": s_date, "End": e_date},
                Granularity="MONTHLY",
                Metrics=["UnblendedCost"],
                GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
                Filter=gross_filter,
            )
            svc_gross_totals = {}
            for row in g_svc_resp.get("ResultsByTime", []):
                for grp in row.get("Groups", []):
                    svc_name = grp["Keys"][0]
                    amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                    svc_gross_totals[svc_name] = svc_gross_totals.get(svc_name, 0.0) + amt

            g_reg_resp = ce.get_cost_and_usage(
                TimePeriod={"Start": s_date, "End": e_date},
                Granularity="MONTHLY",
                Metrics=["UnblendedCost"],
                GroupBy=[{"Type": "DIMENSION", "Key": "REGION"}],
                Filter=gross_filter,
            )
            reg_gross_totals = {}
            for row in g_reg_resp.get("ResultsByTime", []):
                for grp in row.get("Groups", []):
                    reg_name = grp["Keys"][0] or "global"
                    amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                    reg_gross_totals[reg_name] = reg_gross_totals.get(reg_name, 0.0) + amt

        all_svcs = set(svc_gross_totals) | set(svc_net_totals)
        svc_denom = sum(max(0.0, svc_gross_totals.get(k, 0.0)) for k in all_svcs) or 0.0
        by_service = []
        for k in all_svcs:
            g_amt = round(svc_gross_totals.get(k, 0.0), 4)
            n_amt = round(svc_net_totals.get(k, 0.0), 4)
            c_amt = round(max(0.0, g_amt - n_amt), 4)
            display_amt = g_amt if has_credit_activity else n_amt
            by_service.append(
                ServiceCostBreakdown(
                    service=k,
                    amount=display_amt,
                    gross_amount=g_amt,
                    credit_amount=c_amt,
                    net_amount=n_amt,
                    currency=currency,
                    percentage=round((max(0.0, display_amt) / svc_denom) * 100.0, 2) if svc_denom > 0 else 0.0,
                    cost_type="credit_covered_usage" if (has_credit_activity and c_amt > 0) else "actual_billed",
                )
            )
        by_service.sort(key=lambda x: x.amount, reverse=True)

        all_regs = set(reg_gross_totals) | set(reg_net_totals)
        reg_denom = sum(max(0.0, reg_gross_totals.get(k, 0.0)) for k in all_regs) or 0.0
        by_region = []
        for k in all_regs:
            g_amt = round(reg_gross_totals.get(k, 0.0), 4)
            n_amt = round(reg_net_totals.get(k, 0.0), 4)
            c_amt = round(max(0.0, g_amt - n_amt), 4)
            display_amt = g_amt if has_credit_activity else n_amt
            by_region.append(
                RegionCostBreakdown(
                    region=k,
                    amount=display_amt,
                    gross_amount=g_amt,
                    credit_amount=c_amt,
                    net_amount=n_amt,
                    currency=currency,
                    percentage=round((max(0.0, display_amt) / reg_denom) * 100.0, 2) if reg_denom > 0 else 0.0,
                    cost_type="credit_covered_usage" if (has_credit_activity and c_amt > 0) else "actual_billed",
                )
            )
        by_region.sort(key=lambda x: x.amount, reverse=True)

        gross_cur = mom_gross_cur if mom_gross_cur is not None else net_cur_month
        gross_prev = mom_gross_prev if mom_gross_prev is not None else net_prev_month
        cur_month_spend = gross_cur if has_credit_activity else net_cur_month
        prev_month_spend = gross_prev if has_credit_activity else net_prev_month

        gross_period = round(sum((t.gross_amount or 0.0) for t in trends), 4)
        net_period = round(sum((t.net_amount or 0.0) for t in trends), 4)
        credits_period = round(max(0.0, gross_period - net_period), 4)
        total_period = gross_period if has_credit_activity else net_period

        delta: Optional[float] = None
        delta_pct: Optional[float] = None
        if cur_month_spend is not None and prev_month_spend is not None:
            delta = round(cur_month_spend - prev_month_spend, 4)
            if prev_month_spend > 0:
                delta_pct = round((delta / prev_month_spend) * 100.0, 2)

        _persist_cost_trends(db, user.id, ctx.connection.id, norm_granularity, trends)

        ttl = get_settings().cost_explorer_cache_ttl_seconds
        has_usage_data = bool(trends or by_service) and (total_period > 0 or net_period > 0 or bool(by_service))
        status = "ok" if (trends or by_service) else "empty"
        if has_credit_activity:
            message = (
                f"Loaded AWS Cost Explorer billing ({norm_granularity}) from {s_date} to {e_date}. "
                f"Gross resource usage is ${gross_period:.2f} with ${credits_period:.2f} covered by AWS Credits (Net out-of-pocket: ${net_period:.2f})."
            )
        elif status == "ok":
            message = f"Loaded actual AWS Cost Explorer billing data ({norm_granularity}) from {s_date} to {e_date}."
        else:
            message = "Cost Explorer returned no billing records for this period (data may be delayed up to 24h after activation or usage)."

        payload = CostAnalysisResponse(
            status=status,
            data_origin="aws_live",
            granularity=norm_granularity,
            start_date=s_date,
            end_date=e_date,
            currency=currency,
            cost_type_label=(
                "Gross Usage (Pre-Credit) + AWS Credits Breakdown"
                if has_credit_activity
                else "Actual AWS Billed Cost (Unblended)"
            ),
            current_month_spend=cur_month_spend,
            previous_month_spend=prev_month_spend,
            gross_current_month_spend=gross_cur,
            gross_previous_month_spend=gross_prev,
            credits_applied_current_month=mom_credit_cur if has_credit_activity else 0.0,
            credits_applied_previous_month=mom_credit_prev if has_credit_activity else 0.0,
            net_current_month_spend=net_cur_month,
            net_previous_month_spend=net_prev_month,
            month_over_month_delta=delta,
            month_over_month_pct=delta_pct,
            total_period_spend=total_period,
            gross_period_spend=gross_period,
            credits_applied_period=credits_period,
            net_period_spend=net_period,
            retrieved_at=utcnow_iso(),
            message=message,
            cache_note=f"Cached per tenant for {ttl // 3600}h to minimize AWS Cost Explorer API fees ($0.01/request).",
            trends=trends,
            by_service=by_service,
            by_region=by_region,
        ).model_dump()
        set_cached_payload(db, user.id, ctx.connection.id, suffix, payload, ttl)
        return CostAnalysisResponse(**payload)

    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        if code == "DataUnavailableException":
            msg = "AWS Cost Explorer data is not yet available (new accounts or newly enabled Cost Explorer may take up to 24 hours to populate)."
        logger.warning("Cost Explorer query failed for user=%s (%s): %s", user.id, code, msg)
        return CostAnalysisResponse(
            status=status,
            data_origin="unavailable",
            granularity=norm_granularity,
            start_date=s_date,
            end_date=e_date,
            retrieved_at=utcnow_iso(),
            message=msg,
            error_code=code,
        )
