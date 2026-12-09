"""AWS Cost Explorer integration service with SQLite TTL caching."""

from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import CostRecord
from app.schemas.costs import (
    CostAnalysisResponse,
    CostTrendPoint,
    RegionCostBreakdown,
    ServiceCostBreakdown,
)
from app.services.aws_client import (
    classify_aws_error,
    clear_cache_prefix,
    get_aws_client,
    get_cached_payload,
    set_cached_payload,
    utcnow_iso,
)


logger = logging.getLogger("cloudpulse.costs")


def _default_date_window(granularity: str) -> tuple[str, str]:
    today = date.today()
    # Cost Explorer end date is exclusive; use tomorrow so today's partial data is included if available
    end = (today + timedelta(days=1)).isoformat()
    if granularity == "MONTHLY":
        # Last 6 months starting on 1st of month
        first_this_month = today.replace(day=1)
        start_month = (first_this_month - timedelta(days=150)).replace(day=1)
        return start_month.isoformat(), end
    # DAILY: last 30 days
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


def _persist_cost_trends(db: Session, granularity: str, trends: List[CostTrendPoint]) -> None:
    for pt in trends:
        existing = (
            db.query(CostRecord)
            .filter(
                CostRecord.period_start == pt.period_start,
                CostRecord.period_end == pt.period_end,
                CostRecord.granularity == granularity,
                CostRecord.service_name == "TOTAL",
                CostRecord.region == "ALL",
            )
            .first()
        )
        if existing:
            existing.amount = pt.amount
            existing.currency = pt.currency
            existing.recorded_at = datetime.now(timezone.utc)
        else:
            db.add(
                CostRecord(
                    period_start=pt.period_start,
                    period_end=pt.period_end,
                    granularity=granularity,
                    service_name="TOTAL",
                    region="ALL",
                    amount=pt.amount,
                    currency=pt.currency,
                    cost_type="actual_billed",
                )
            )
    db.commit()


def get_cost_analysis(
    db: Session,
    granularity: str = "MONTHLY",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    service_filter: Optional[str] = None,
    region_filter: Optional[str] = None,
    force_refresh: bool = False,
) -> CostAnalysisResponse:
    """Query AWS Cost Explorer for actual unblended spend, trends, service & region breakdowns."""
    norm_granularity = "DAILY" if granularity.upper() == "DAILY" else "MONTHLY"
    default_start, default_end = _default_date_window(norm_granularity)
    s_date = start_date or default_start
    e_date = end_date or default_end

    cache_key = f"ce:{norm_granularity}:{s_date}:{e_date}:{service_filter or 'ALL'}:{region_filter or 'ALL'}"
    if not force_refresh:
        cached = get_cached_payload(db, cache_key)
        if cached:
            cached["data_origin"] = "aws_cached"
            return CostAnalysisResponse(**cached)
    else:
        clear_cache_prefix(db, "ce:")

    try:
        # Cost Explorer endpoint lives in us-east-1 globally
        ce = get_aws_client("ce", region="us-east-1")
        ce_filter = _build_ce_filter(service_filter, region_filter)

        trend_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": norm_granularity,
            "Metrics": ["UnblendedCost"],
        }
        if ce_filter:
            trend_kwargs["Filter"] = ce_filter

        trend_resp = ce.get_cost_and_usage(**trend_kwargs)
        trends: List[CostTrendPoint] = []
        currency = "USD"
        for row in trend_resp.get("ResultsByTime", []):
            metric = row.get("Total", {}).get("UnblendedCost", {})
            amount = round(float(metric.get("Amount", 0.0)), 4)
            currency = metric.get("Unit", currency)
            trends.append(
                CostTrendPoint(
                    period_start=row["TimePeriod"]["Start"],
                    period_end=row["TimePeriod"]["End"],
                    amount=amount,
                    currency=currency,
                )
            )

        # Service breakdown for the selected window
        svc_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": "MONTHLY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        }
        if ce_filter:
            svc_kwargs["Filter"] = ce_filter
        svc_resp = ce.get_cost_and_usage(**svc_kwargs)

        svc_totals: Dict[str, float] = {}
        for row in svc_resp.get("ResultsByTime", []):
            for grp in row.get("Groups", []):
                svc_name = grp["Keys"][0]
                amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                svc_totals[svc_name] = svc_totals.get(svc_name, 0.0) + amt

        total_period = round(sum(t.amount for t in trends), 4)
        svc_denom = sum(svc_totals.values()) or 0.0
        by_service = [
            ServiceCostBreakdown(
                service=k,
                amount=round(v, 4),
                currency=currency,
                percentage=round((v / svc_denom) * 100.0, 2) if svc_denom > 0 else 0.0,
            )
            for k, v in sorted(svc_totals.items(), key=lambda x: x[1], reverse=True)
        ]

        # Region breakdown for the selected window
        reg_kwargs: Dict[str, Any] = {
            "TimePeriod": {"Start": s_date, "End": e_date},
            "Granularity": "MONTHLY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "REGION"}],
        }
        if ce_filter:
            reg_kwargs["Filter"] = ce_filter
        reg_resp = ce.get_cost_and_usage(**reg_kwargs)

        reg_totals: Dict[str, float] = {}
        for row in reg_resp.get("ResultsByTime", []):
            for grp in row.get("Groups", []):
                reg_name = grp["Keys"][0] or "global"
                amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                reg_totals[reg_name] = reg_totals.get(reg_name, 0.0) + amt

        reg_denom = sum(reg_totals.values()) or 0.0
        by_region = [
            RegionCostBreakdown(
                region=k,
                amount=round(v, 4),
                currency=currency,
                percentage=round((v / reg_denom) * 100.0, 2) if reg_denom > 0 else 0.0,
            )
            for k, v in sorted(reg_totals.items(), key=lambda x: x[1], reverse=True)
        ]

        # Current Month vs Previous Month actual comparison
        today = date.today()
        cur_start = today.replace(day=1)
        prev_end = cur_start
        prev_start = (cur_start - timedelta(days=1)).replace(day=1)
        tomorrow = today + timedelta(days=1)

        mom_resp = ce.get_cost_and_usage(
            TimePeriod={"Start": prev_start.isoformat(), "End": tomorrow.isoformat()},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
        )
        mom_rows = mom_resp.get("ResultsByTime", [])
        prev_month_spend: Optional[float] = None
        cur_month_spend: Optional[float] = None
        for r in mom_rows:
            p_start = r["TimePeriod"]["Start"]
            amt = round(float(r["Total"]["UnblendedCost"]["Amount"]), 4)
            if p_start == prev_start.isoformat():
                prev_month_spend = amt
            elif p_start == cur_start.isoformat():
                cur_month_spend = amt

        delta: Optional[float] = None
        delta_pct: Optional[float] = None
        if cur_month_spend is not None and prev_month_spend is not None:
            delta = round(cur_month_spend - prev_month_spend, 4)
            if prev_month_spend > 0:
                delta_pct = round((delta / prev_month_spend) * 100.0, 2)

        _persist_cost_trends(db, norm_granularity, trends)

        ttl = get_settings().cost_explorer_cache_ttl_seconds
        status = "ok" if (trends or by_service) else "empty"
        message = (
            f"Loaded actual AWS Cost Explorer billing data ({norm_granularity}) from {s_date} to {e_date}."
            if status == "ok"
            else "Cost Explorer returned no billing records for this period (data may be delayed up to 24h after activation or account usage)."
        )

        payload = CostAnalysisResponse(
            status=status,
            data_origin="aws_live",
            granularity=norm_granularity,
            start_date=s_date,
            end_date=e_date,
            currency=currency,
            current_month_spend=cur_month_spend,
            previous_month_spend=prev_month_spend,
            month_over_month_delta=delta,
            month_over_month_pct=delta_pct,
            total_period_spend=total_period,
            retrieved_at=utcnow_iso(),
            message=message,
            cache_note=f"Cached for {ttl // 3600}h to minimize AWS Cost Explorer API fees ($0.01/request).",
            trends=trends,
            by_service=by_service,
            by_region=by_region,
        ).model_dump()
        set_cached_payload(db, cache_key, payload, ttl)
        return CostAnalysisResponse(**payload)

    except Exception as exc:
        status, code, msg = classify_aws_error(exc)
        if code == "DataUnavailableException":
            msg = "AWS Cost Explorer data is not yet available (new accounts or newly enabled Cost Explorer may take up to 24 hours to populate)."
        logger.warning("Cost Explorer query failed (%s): %s", code, msg)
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
