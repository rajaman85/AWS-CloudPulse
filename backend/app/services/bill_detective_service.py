"""Bill Detective AI: deterministic Cost Explorer investigation & MoM delta analysis service."""

from datetime import date, timedelta
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import BillingInvestigation, BudgetRecord, User
from app.schemas.bill_detective import (
    BillingOverviewOut,
    EvidenceItemOut,
    InvestigationHistoryItemOut,
    InvestigationResponseOut,
    ServiceCostDeltaOut,
)
from app.schemas.costs import CostTrendPoint, RegionCostBreakdown, ServiceCostBreakdown
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError, get_customer_context, utcnow_iso
from app.services.cost_explorer_service import NON_CREDIT_FILTER, get_cost_analysis
from app.services.discovery_service import discover_ec2, discover_ebs
from app.services.recommendation_engine import generate_recommendations


logger = logging.getLogger("cloudpulse.bill_detective")


def _get_service_mom_deltas(db: Session, user: User, connection_id: Optional[int]) -> List[ServiceCostDeltaOut]:
    """Query Cost Explorer monthly per-service spend for previous month vs current MTD."""
    today = date.today()
    cur_start = today.replace(day=1)
    prev_start = (cur_start - timedelta(days=1)).replace(day=1)
    tomorrow = today + timedelta(days=1)

    try:
        ctx = get_customer_context(db, user, connection_id=connection_id)
        ce = ctx.client("ce", region_override="us-east-1")
        resp = ce.get_cost_and_usage(
            TimePeriod={"Start": prev_start.isoformat(), "End": tomorrow.isoformat()},
            Granularity="MONTHLY",
            Metrics=["UnblendedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
            Filter=NON_CREDIT_FILTER,
        )
        prev_map: Dict[str, float] = {}
        cur_map: Dict[str, float] = {}
        for row in resp.get("ResultsByTime", []):
            p_start = row["TimePeriod"]["Start"]
            target = prev_map if p_start == prev_start.isoformat() else (cur_map if p_start == cur_start.isoformat() else None)
            if target is None:
                continue
            for grp in row.get("Groups", []):
                svc = grp["Keys"][0]
                amt = float(grp["Metrics"]["UnblendedCost"]["Amount"])
                target[svc] = target.get(svc, 0.0) + amt

        all_svcs = set(prev_map) | set(cur_map)
        deltas: List[ServiceCostDeltaOut] = []
        for svc in all_svcs:
            p_val = round(prev_map.get(svc, 0.0), 4)
            c_val = round(cur_map.get(svc, 0.0), 4)
            diff = round(c_val - p_val, 4)
            pct = round((diff / p_val) * 100.0, 1) if p_val > 0 else (100.0 if c_val > 0 else 0.0)
            deltas.append(
                ServiceCostDeltaOut(
                    service=svc,
                    previous_month_usd=p_val,
                    current_month_usd=c_val,
                    delta_usd=diff,
                    pct_change=pct,
                )
            )
        deltas.sort(key=lambda d: d.delta_usd, reverse=True)
        return deltas
    except Exception as exc:
        logger.debug("Service MoM delta query skipped/failed: %s", exc)
        return []


def _get_ce_forecast(db: Session, user: User, connection_id: Optional[int]) -> Tuple[Optional[float], str]:
    today = date.today()
    month_end = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    try:
        ctx = get_customer_context(db, user, connection_id=connection_id)
        ce = ctx.client("ce", region_override="us-east-1")
        resp = ce.get_cost_forecast(
            TimePeriod={"Start": today.isoformat(), "End": month_end.isoformat()},
            Metric="UNBLENDED_COST",
            Granularity="MONTHLY",
        )
        amt = resp.get("Total", {}).get("Amount")
        if amt is not None:
            return round(float(amt), 2), "aws_cost_explorer_forecast"
    except Exception as exc:
        logger.debug("Cost Explorer forecast unavailable: %s", exc)
    return None, "unavailable"


def get_billing_overview(
    db: Session,
    user: User,
    connection_id: Optional[int] = None,
    demo: bool = False,
) -> BillingOverviewOut:
    """Return billing overview grounded strictly in Cost Explorer or isolated DEMO DATA."""
    today = date.today()
    if demo:
        dc = demo_service.get_demo_costs()
        daily = [
            CostTrendPoint(
                period_start=(today - timedelta(days=6 - i)).isoformat(),
                period_end=(today - timedelta(days=5 - i)).isoformat(),
                amount=round(6.8 + (i % 4) * 1.4, 2),
                currency="USD",
                cost_type="demo",
            )
            for i in range(7)
        ]
        deltas = [
            ServiceCostDeltaOut(service="Amazon Elastic Compute Cloud", previous_month_usd=26.10, current_month_usd=32.60, delta_usd=6.50, pct_change=24.9),
            ServiceCostDeltaOut(service="Amazon Relational Database Service", previous_month_usd=19.80, current_month_usd=21.10, delta_usd=1.30, pct_change=6.6),
            ServiceCostDeltaOut(service="Amazon Simple Storage Service", previous_month_usd=9.40, current_month_usd=9.80, delta_usd=0.40, pct_change=4.3),
        ]
        return BillingOverviewOut(
            status="ok",
            data_origin="demo",
            is_demo=True,
            is_incomplete=True,
            incomplete_notice="DEMO DATA: Month-to-date figures are simulated sample numbers through day 10 of the cycle.",
            currency="USD",
            current_month_spend_usd=dc["current_month_spend"],
            previous_month_spend_usd=dc["previous_month_spend"],
            gross_current_month_spend_usd=dc.get("gross_current_month_spend"),
            credits_applied_current_month_usd=dc.get("credits_applied_current_month"),
            net_current_month_spend_usd=dc.get("net_current_month_spend"),
            month_over_month_delta_usd=dc["month_over_month_delta"],
            month_over_month_pct=dc["month_over_month_pct"],
            forecasted_monthly_spend_usd=92.10,
            forecast_source="demo_projection",
            top_services=[ServiceCostBreakdown(**s) for s in dc["by_service"]],
            by_region=[RegionCostBreakdown(**r) for r in dc["by_region"]],
            daily_trend=daily,
            largest_increases=deltas,
            retrieved_at=utcnow_iso(),
            message="DEMO DATA: Sample billing overview for Bill Detective AI exploration.",
        )

    monthly = get_cost_analysis(db, user, granularity="MONTHLY", connection_id=connection_id)
    if monthly.data_origin == "unavailable":
        return BillingOverviewOut(
            status=monthly.status,
            data_origin="unavailable",
            is_demo=False,
            is_incomplete=True,
            incomplete_notice="Billing data is unavailable until a verified customer AWS account with Cost Explorer access is connected.",
            retrieved_at=utcnow_iso(),
            message=monthly.message,
        )

    cur_start = today.replace(day=1).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    daily = get_cost_analysis(
        db, user, granularity="DAILY", start_date=max((today - timedelta(days=29)).isoformat(), cur_start), end_date=tomorrow, connection_id=connection_id
    )
    forecast_amt, forecast_src = _get_ce_forecast(db, user, connection_id=connection_id)
    deltas = _get_service_mom_deltas(db, user, connection_id=connection_id)

    return BillingOverviewOut(
        status=monthly.status,
        data_origin=monthly.data_origin,
        is_demo=False,
        is_incomplete=True,
        incomplete_notice=(
            f"Month-to-date window reflects day 1 through day {today.day} of {today.strftime('%B %Y')}. "
            "AWS Cost Explorer usage and billing updates may lag up to 24 hours."
        ),
        currency=monthly.currency,
        current_month_spend_usd=monthly.current_month_spend,
        previous_month_spend_usd=monthly.previous_month_spend,
        gross_current_month_spend_usd=monthly.gross_current_month_spend,
        credits_applied_current_month_usd=monthly.credits_applied_current_month,
        net_current_month_spend_usd=monthly.net_current_month_spend,
        month_over_month_delta_usd=monthly.month_over_month_delta,
        month_over_month_pct=monthly.month_over_month_pct,
        forecasted_monthly_spend_usd=forecast_amt,
        forecast_source=forecast_src,
        top_services=monthly.by_service,
        by_region=monthly.by_region,
        daily_trend=daily.trends,
        largest_increases=[d for d in deltas if d.delta_usd != 0][:8],
        retrieved_at=utcnow_iso(),
        message=monthly.message,
    )


def _match_service_keyword(q: str) -> Optional[Tuple[str, str]]:
    checks = [
        ("ec2", "EC2"),
        ("elastic compute", "EC2"),
        ("rds", "RDS"),
        ("database", "RDS"),
        ("s3", "S3"),
        ("storage", "S3"),
        ("lambda", "Lambda"),
        ("ebs", "EBS"),
        ("cloudfront", "CloudFront"),
    ]
    for kw, label in checks:
        if kw in q:
            return kw, label
    return None


def investigate_billing_question(
    db: Session,
    user: User,
    question: str,
    connection_id: Optional[int] = None,
    demo: bool = False,
) -> InvestigationResponseOut:
    """Analyze real customer Cost Explorer + Resource + Budget data using deterministic rules."""
    q_clean = question.strip()
    q_lower = q_clean.lower()

    overview = get_billing_overview(db, user, connection_id=connection_id, demo=demo)
    if overview.data_origin == "unavailable":
        resp = InvestigationResponseOut(
            question=q_clean,
            main_finding="Billing investigation cannot run because AWS Cost Explorer data is currently unavailable for your account.",
            supporting_evidence=[EvidenceItemOut(label="Data Status", value=overview.message, source="Cost Explorer")],
            relevant_services=[],
            possible_causes=[
                "No verified cross-account AWS IAM role is connected yet.",
                "Cost Explorer may not be enabled or may still be populating (<24h), or the IAM role lacks ce:GetCostAndUsage.",
            ],
            recommended_actions=[
                "Connect or verify your AWS account under Connect AWS Account, or enable Demo Mode to explore sample data safely."
            ],
            confidence_level="low",
            engine_mode="deterministic_rules",
            data_origin="unavailable",
            data_status=overview.status,
            is_demo=False,
            created_at=utcnow_iso(),
        )
        return _persist_investigation(db, user.id, connection_id, resp) if not demo else resp

    # Gather supporting context (recommendations, budgets, EC2/EBS/RDS resources) without failing if partial
    if demo:
        rec_data = demo_service.get_demo_recommendations()
        recs_items = rec_data.get("items", [])
        ec2_items = demo_service.get_demo_ec2().get("items", [])
        ebs_items = demo_service.get_demo_ebs().get("items", [])
    else:
        try:
            rec_res = generate_recommendations(db, user, connection_id=connection_id)
            recs_items = [r.model_dump() for r in rec_res.items]
        except Exception:
            recs_items = []
        try:
            ec2_res = discover_ec2(db, user, connection_id=connection_id)
            ec2_items = [i.model_dump() for i in ec2_res.items]
        except Exception:
            ec2_items = []
        try:
            ebs_res = discover_ebs(db, user, connection_id=connection_id)
            ebs_items = [v.model_dump() for v in ebs_res.items]
        except Exception:
            ebs_items = []

    user_budgets = (
        db.query(BudgetRecord)
        .filter(BudgetRecord.user_id == user.id, BudgetRecord.is_active.is_(True))
        .all()
    )
    active_limit = user_budgets[0].monthly_limit_usd if user_budgets else get_settings().monthly_budget_usd

    cur_m = overview.current_month_spend_usd
    prev_m = overview.previous_month_spend_usd
    delta_m = overview.month_over_month_delta_usd
    pct_m = overview.month_over_month_pct
    top_svc = overview.top_services[0] if overview.top_services else None
    top_reg = overview.by_region[0] if overview.by_region else None
    top_inc = next((d for d in overview.largest_increases if d.delta_usd > 0), None)

    evidence: List[EvidenceItemOut] = []
    relevant_services: List[str] = [s.service for s in overview.top_services[:3]]
    causes: List[str] = []
    actions: List[str] = []
    confidence = "high" if overview.top_services else "medium"
    prefix = "DEMO DATA: " if demo else ""

    if cur_m is not None:
        evidence.append(EvidenceItemOut(label="Current Month Gross/Tracked Spend (MTD)", value=f"${cur_m:.2f}", source=overview.data_origin))
    if (overview.credits_applied_current_month_usd or 0.0) > 0:
        evidence.append(
            EvidenceItemOut(
                label="AWS Credits Applied (MTD)",
                value=f"-${overview.credits_applied_current_month_usd:.2f} (Net Invoice: ${overview.net_current_month_spend_usd or 0.0:.2f})",
                source="Cost Explorer (RECORD_TYPE=Credit)",
            )
        )
    if prev_m is not None:
        evidence.append(EvidenceItemOut(label="Previous Month Spend", value=f"${prev_m:.2f}", source=overview.data_origin))
    if overview.forecasted_monthly_spend_usd is not None:
        evidence.append(EvidenceItemOut(label="Forecasted End-of-Month Spend", value=f"${overview.forecasted_monthly_spend_usd:.2f}", source=overview.forecast_source))

    svc_match = _match_service_keyword(q_lower)

    # Route by deterministic analytical intent
    if any(k in q_lower for k in ("credit", "credits", "free tier", "why $0", "why 0", "showing 0")):
        cred = overview.credits_applied_current_month_usd or 0.0
        gross = overview.gross_current_month_spend_usd if overview.gross_current_month_spend_usd is not None else cur_m
        net = overview.net_current_month_spend_usd if overview.net_current_month_spend_usd is not None else 0.0
        if cred > 0 and gross is not None:
            top_credit_svcs = [s for s in overview.top_services if (s.credit_amount or s.amount) > 0][:4]
            svc_summary = ", ".join(
                f"{s.service} (${(s.credit_amount if (s.credit_amount or 0) > 0 else s.amount):.2f})"
                for s in top_credit_svcs
            )
            main_finding = (
                f"{prefix}AWS Promotional/Free Credits covered ${cred:.2f} of your ${gross:.2f} gross resource usage this month "
                f"(leaving a net invoice of ${net:.2f}). Top services consuming credits: {svc_summary or 'see service table'}."
            )
            for s in top_credit_svcs:
                evidence.append(
                    EvidenceItemOut(
                        label=f"Credit Usage: {s.service}",
                        value=f"${(s.credit_amount if (s.credit_amount or 0) > 0 else s.amount):.2f} covered by credits",
                        source="Cost Explorer",
                    )
                )
            causes.append("Standard net UnblendedCost nets positive Usage against negative Credit line items to $0.00.")
            causes.append(f"Excluding RECORD_TYPE=Credit reveals ${gross:.2f} of actual credit-funded resource consumption.")
        else:
            main_finding = (
                f"{prefix}Cost Explorer currently shows ${cred:.2f} in applied credits and ${gross or 0.0:.2f} in gross usage for this period. "
                "Note: AWS Billing Console credit balances update slightly faster than Cost Explorer daily feeds (up to 24h lag)."
            )
            confidence = "medium"
            causes.append("AWS Cost Explorer updates usage and credit records within 24 hours of resource activity.")
        actions.append("Inspect the Service Breakdown in Cost Explorer to verify gross pre-credit charges per service.")
        actions.append("Note that CloudPulse Cost Explorer API calls themselves cost $0.01/request (cached 6h to protect credits).")

    elif any(k in q_lower for k in ("budget", "exceed", "limit", "threshold", "overrun")):
        proj = overview.forecasted_monthly_spend_usd
        if proj is None and cur_m is not None:
            today = date.today()
            days_in_month = 30
            proj = round((cur_m / max(today.day, 1)) * days_in_month, 2)
            proj_note = "linear daily-rate projection"
        else:
            proj_note = "AWS Cost Explorer forecast"

        if cur_m is None:
            main_finding = f"{prefix}Unable to assess budget exceedance because current month spending data is empty or delayed."
            confidence = "low"
        elif proj is not None and proj > active_limit:
            over_by = round(proj - active_limit, 2)
            main_finding = (
                f"{prefix}Yes — based on your {proj_note} (${proj:.2f}), you are on track to exceed your "
                f"${active_limit:.2f}/mo budget by ~${over_by:.2f}."
            )
            causes.append(f"Current MTD spend is ${cur_m:.2f} ({round((cur_m / active_limit) * 100, 1)}% of ${active_limit:.2f} budget).")
            if top_svc:
                causes.append(f"{top_svc.service} accounts for {top_svc.percentage:.1f}% (${top_svc.amount:.2f}) of period spend.")
        else:
            rem = round(active_limit - (cur_m or 0.0), 2)
            main_finding = (
                f"{prefix}Currently within budget: MTD spend is ${cur_m:.2f} against your ${active_limit:.2f}/mo target "
                f"(${rem:.2f} remaining; projected ${proj:.2f} via {proj_note})."
            )
        evidence.append(EvidenceItemOut(label="Active Monthly Budget", value=f"${active_limit:.2f}", source="Budget Guardian"))
        actions.append("Configure 50%, 80%, and 100% proactive alerts in Budget Guardian.")
        if recs_items:
            actions.append(f"Review {len(recs_items)} optimization recommendations to lower monthly run rate.")

    elif any(k in q_lower for k in ("saving", "save", "optimize", "waste", "reduce")):
        if recs_items:
            total_save = round(sum(float(r.get("estimated_monthly_savings_usd") or 0) for r in recs_items), 2)
            top_rec = max(recs_items, key=lambda r: float(r.get("estimated_monthly_savings_usd") or 0))
            main_finding = (
                f"{prefix}CloudPulse identified {len(recs_items)} optimization candidate(s) with ~${total_save:.2f}/mo "
                f"in defensible estimated savings. Top candidate: {top_rec.get('resource_type')} {top_rec.get('resource_id')} "
                f"(~${float(top_rec.get('estimated_monthly_savings_usd') or 0):.2f}/mo)."
            )
            evidence.append(EvidenceItemOut(label="Identified Monthly Savings", value=f"${total_save:.2f}/mo across {len(recs_items)} candidate(s)", source="Recommendations Engine"))
            for r in recs_items[:3]:
                causes.append(f"{r.get('resource_type')} ({r.get('resource_id')}): {r.get('reason')}")
                actions.append(str(r.get("suggested_action")))
        else:
            main_finding = f"{prefix}No underutilized or idle resource recommendations were triggered from your currently discovered AWS inventory."
            confidence = "medium"
            actions.append("Check Architecture Cost Twin for design-level alternatives such as Graviton or S3 Infrequent Access.")

    elif any(k in q_lower for k in ("region", "where", "location")):
        if top_reg:
            main_finding = (
                f"{prefix}Your highest spending region is {top_reg.region} at ${top_reg.amount:.2f} "
                f"({top_reg.percentage:.1f}% of tracked spend)."
            )
            for r in overview.by_region[:4]:
                evidence.append(EvidenceItemOut(label=f"Region: {r.region}", value=f"${r.amount:.2f} ({r.percentage:.1f}%)", source=overview.data_origin))
            causes.append(f"Primary workloads and storage footprint are concentrated in {top_reg.region}.")
            actions.append("Verify whether unused snapshots, EIPs, or dev instances remain running in secondary regions.")
        else:
            main_finding = f"{prefix}Region-level Cost Explorer breakdown returned no billed records for this period."
            confidence = "low"

    elif svc_match and any(k in q_lower for k in ("explain", "why", "cost", "spend", "detail", "what")):
        kw, label = svc_match
        matched_services = [s for s in overview.top_services if kw in s.service.lower() or (kw == "rds" and "relational database" in s.service.lower()) or (kw == "s3" and "simple storage" in s.service.lower())]
        if matched_services:
            svc_row = matched_services[0]
            relevant_services = [svc_row.service]
            main_finding = (
                f"{prefix}{svc_row.service} represents ${svc_row.amount:.2f} ({svc_row.percentage:.1f}% of period spend)."
            )
            evidence.append(EvidenceItemOut(label=svc_row.service, value=f"${svc_row.amount:.2f} ({svc_row.percentage:.1f}%)", source=overview.data_origin))
            svc_delta = next((d for d in overview.largest_increases if d.service == svc_row.service), None)
            if svc_delta:
                evidence.append(EvidenceItemOut(label="MoM Service Change", value=f"${svc_delta.previous_month_usd:.2f} -> ${svc_delta.current_month_usd:.2f} ({svc_delta.delta_usd:+.2f})", source="Cost Explorer"))
            if label == "EC2" and ec2_items:
                running = [i for i in ec2_items if i.get("state") == "running"]
                causes.append(f"Discovered {len(ec2_items)} EC2 instance(s) ({len(running)} currently running) driving compute/EBS charges.")
            elif label == "EBS" and ebs_items:
                unattached = [v for v in ebs_items if v.get("state") == "available"]
                causes.append(f"Discovered {len(ebs_items)} EBS volume(s), including {len(unattached)} unattached volume(s).")
            else:
                causes.append(f"Usage charges accumulated under Cost Explorer dimension '{svc_row.service}'.")
            actions.append(f"Model alternative {label} sizing/storage options in Architecture Cost Twin before modifying production infrastructure.")
        else:
            main_finding = f"{prefix}No billed usage was recorded under {label} in your Cost Explorer breakdown for this window."
            confidence = "medium"

    elif any(k in q_lower for k in ("most", "highest", "top", "biggest")):
        if top_svc:
            main_finding = (
                f"{prefix}Your highest-cost AWS service is {top_svc.service} at ${top_svc.amount:.2f} "
                f"({top_svc.percentage:.1f}% of total spend)."
            )
            for s in overview.top_services[:4]:
                evidence.append(EvidenceItemOut(label=s.service, value=f"${s.amount:.2f} ({s.percentage:.1f}%)", source=overview.data_origin))
            causes.append(f"{top_svc.service} dominates billing share across the selected window.")
            actions.append("Inspect utilization metrics for this service and review idle/rightsizing recommendations.")
        else:
            main_finding = f"{prefix}Cost Explorer returned no service-level charges for this window."
            confidence = "low"

    else:
        # "Why did my AWS bill increase?" / "What changed compared with last month?" / general analysis
        if delta_m is not None and delta_m > 0:
            pct_str = f" (+{pct_m:.1f}%)" if pct_m is not None else ""
            driver_str = (
                f" The primary driver is {top_inc.service} (${top_inc.delta_usd:+.2f} MoM)."
                if top_inc
                else ""
            )
            main_finding = (
                f"{prefix}Spending increased by ${delta_m:.2f}{pct_str} from ${prev_m:.2f} last month to ${cur_m:.2f} MTD.{driver_str}"
            )
        elif delta_m is not None and delta_m < 0:
            pct_str = f" ({pct_m:.1f}%)" if pct_m is not None else ""
            main_finding = (
                f"{prefix}Spending is currently ${abs(delta_m):.2f} lower{pct_str} than last month (${cur_m:.2f} MTD vs ${prev_m:.2f} last full month); note MTD only covers elapsed days so far."
            )
        elif cur_m is not None:
            main_finding = f"{prefix}Current month-to-date spending is ${cur_m:.2f}. Previous month comparison is unavailable or $0.00."
            confidence = "medium"
        else:
            main_finding = f"{prefix}No billed usage records were returned yet for this period."
            confidence = "low"

        if top_inc:
            evidence.append(
                EvidenceItemOut(
                    label=f"Largest Service Increase ({top_inc.service})",
                    value=f"${top_inc.previous_month_usd:.2f} -> ${top_inc.current_month_usd:.2f} (${top_inc.delta_usd:+.2f})",
                    source="Cost Explorer",
                )
            )
            causes.append(f"{top_inc.service} grew by ${top_inc.delta_usd:.2f} month-over-month.")
        if top_svc and top_svc.service not in relevant_services:
            relevant_services.append(top_svc.service)
        if recs_items:
            actions.append(f"Inspect {len(recs_items)} active right-sizing/cleanup recommendations in CloudPulse.")
        actions.append("Compare your deployed spend against your target design in Architecture Cost Twin.")

    if not causes and top_svc:
        causes.append(f"Primary cost contributor: {top_svc.service} (${top_svc.amount:.2f}).")
    if not actions:
        actions.append("Monitor daily Cost Explorer trends and ensure Budget Guardian threshold alerts are active.")

    resp = InvestigationResponseOut(
        question=q_clean,
        main_finding=main_finding,
        supporting_evidence=evidence,
        relevant_services=relevant_services,
        possible_causes=causes,
        recommended_actions=actions,
        confidence_level=confidence,
        engine_mode="deterministic_rules",
        data_origin=overview.data_origin,
        data_status=overview.status,
        is_demo=demo,
        created_at=utcnow_iso(),
    )
    if not demo:
        return _persist_investigation(db, user.id, connection_id, resp)
    return resp


def _persist_investigation(
    db: Session,
    user_id: int,
    connection_id: Optional[int],
    resp: InvestigationResponseOut,
) -> InvestigationResponseOut:
    row = BillingInvestigation(
        user_id=user_id,
        aws_connection_id=connection_id,
        question=resp.question,
        main_finding=resp.main_finding,
        evidence_json=json.dumps([e.model_dump() for e in resp.supporting_evidence]),
        relevant_services_json=json.dumps(resp.relevant_services),
        possible_causes_json=json.dumps(resp.possible_causes),
        recommended_actions_json=json.dumps(resp.recommended_actions),
        confidence_level=resp.confidence_level,
        engine_mode=resp.engine_mode,
        data_origin=resp.data_origin,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    resp.id = row.id
    resp.created_at = row.created_at.isoformat()
    return resp


def list_investigation_history(db: Session, user: User, limit: int = 25) -> List[InvestigationHistoryItemOut]:
    rows = (
        db.query(BillingInvestigation)
        .filter(BillingInvestigation.user_id == user.id)
        .order_by(BillingInvestigation.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        InvestigationHistoryItemOut(
            id=r.id,
            question=r.question,
            main_finding=r.main_finding,
            supporting_evidence=[EvidenceItemOut(**e) for e in json.loads(r.evidence_json or "[]")],
            relevant_services=json.loads(r.relevant_services_json or "[]"),
            possible_causes=json.loads(r.possible_causes_json or "[]"),
            recommended_actions=json.loads(r.recommended_actions_json or "[]"),
            confidence_level=r.confidence_level,
            engine_mode=r.engine_mode,
            data_origin=r.data_origin,
            data_status="ok" if r.data_origin != "unavailable" else "unavailable",
            is_demo=False,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


def delete_investigation(db: Session, user: User, investigation_id: int) -> None:
    row = db.query(BillingInvestigation).filter(BillingInvestigation.id == investigation_id).first()
    if row is None:
        raise FileNotFoundError("Investigation record not found.")
    if row.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to delete this investigation.")
    db.delete(row)
    db.commit()
