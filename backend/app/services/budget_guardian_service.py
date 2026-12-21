"""Smart Budget Guardian: user-managed budgets, deterministic forecasting, predictive warnings & in-app notifications."""

import calendar
from datetime import date, timedelta
import json
import logging
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.db.models import AWSConnection, BudgetRecord, BudgetThreshold, NotificationRecord, User
from app.schemas.budgets import (
    DailyForecastPointOut,
    GuardianAlertWarningOut,
    GuardianBudgetCreate,
    GuardianBudgetMonitoringOut,
    GuardianBudgetUpdate,
    GuardianOverviewResponse,
    GuardianThresholdIn,
    GuardianThresholdStatusOut,
    NotificationFeedOut,
    NotificationOut,
)
from app.services import demo_service
from app.services.aws_client import ConnectionAccessDeniedError, utcnow
from app.services.connection_service import mask_account_id
from app.services.bill_detective_service import _get_service_mom_deltas
from app.services.cost_explorer_service import get_cost_analysis


logger = logging.getLogger("cloudpulse.budget_guardian")


def _validate_connection_ownership(db: Session, user: User, connection_id: Optional[int]) -> Optional[AWSConnection]:
    if connection_id is None:
        return None
    conn = db.query(AWSConnection).filter(AWSConnection.id == connection_id).first()
    if conn is None or conn.user_id != user.id:
        raise ConnectionAccessDeniedError("Referenced AWS connection does not belong to your account.")
    return conn


def _emit_notification_once(
    db: Session,
    user_id: int,
    budget: BudgetRecord,
    category: str,
    severity: str,
    title: str,
    message: str,
    dedupe_key: str,
    evidence: Optional[dict] = None,
) -> None:
    if not budget.in_app_alerts_enabled:
        return
    existing = (
        db.query(NotificationRecord)
        .filter(NotificationRecord.user_id == user_id, NotificationRecord.dedupe_key == dedupe_key)
        .first()
    )
    if existing is not None:
        return
    db.add(
        NotificationRecord(
            user_id=user_id,
            aws_connection_id=budget.aws_connection_id,
            budget_id=budget.id,
            category=category,
            severity=severity,
            title=title,
            message=message,
            evidence_json=json.dumps(evidence or {}),
            dedupe_key=dedupe_key,
            is_read=False,
        )
    )


def create_guardian_budget(db: Session, user: User, body: GuardianBudgetCreate) -> BudgetRecord:
    _validate_connection_ownership(db, user, body.aws_connection_id)
    budget = BudgetRecord(
        user_id=user.id,
        aws_connection_id=body.aws_connection_id,
        name=body.name.strip(),
        monthly_limit_usd=round(float(body.monthly_limit_usd), 2),
        email_alerts_enabled=body.email_alerts_enabled,
        in_app_alerts_enabled=body.in_app_alerts_enabled,
        is_active=True,
    )
    db.add(budget)
    db.flush()

    seen = set()
    thresholds = body.thresholds or [
        GuardianThresholdIn(threshold_pct=50.0, metric_type="ACTUAL"),
        GuardianThresholdIn(threshold_pct=80.0, metric_type="ACTUAL"),
        GuardianThresholdIn(threshold_pct=100.0, metric_type="ACTUAL"),
    ]
    for t in thresholds:
        key = (round(t.threshold_pct, 2), t.metric_type)
        if key in seen:
            continue
        seen.add(key)
        db.add(
            BudgetThreshold(
                budget_id=budget.id,
                user_id=user.id,
                threshold_pct=round(t.threshold_pct, 2),
                metric_type=t.metric_type,
                is_enabled=t.is_enabled,
            )
        )
    db.commit()
    db.refresh(budget)
    return budget


def update_guardian_budget(db: Session, user: User, budget_id: int, body: GuardianBudgetUpdate) -> BudgetRecord:
    budget = db.query(BudgetRecord).filter(BudgetRecord.id == budget_id).first()
    if budget is None:
        raise FileNotFoundError("Budget not found.")
    if budget.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to modify this budget.")

    if "aws_connection_id" in body.model_fields_set:
        _validate_connection_ownership(db, user, body.aws_connection_id)
        budget.aws_connection_id = body.aws_connection_id
    if body.name is not None:
        budget.name = body.name.strip()
    if body.monthly_limit_usd is not None:
        budget.monthly_limit_usd = round(float(body.monthly_limit_usd), 2)
    if body.email_alerts_enabled is not None:
        budget.email_alerts_enabled = body.email_alerts_enabled
    if body.in_app_alerts_enabled is not None:
        budget.in_app_alerts_enabled = body.in_app_alerts_enabled
    if body.is_active is not None:
        budget.is_active = body.is_active

    if body.thresholds is not None:
        db.query(BudgetThreshold).filter(BudgetThreshold.budget_id == budget.id).delete(synchronize_session=False)
        seen = set()
        for t in body.thresholds:
            key = (round(t.threshold_pct, 2), t.metric_type)
            if key in seen:
                continue
            seen.add(key)
            db.add(
                BudgetThreshold(
                    budget_id=budget.id,
                    user_id=user.id,
                    threshold_pct=round(t.threshold_pct, 2),
                    metric_type=t.metric_type,
                    is_enabled=t.is_enabled,
                )
            )
    budget.updated_at = utcnow()
    db.commit()
    db.refresh(budget)
    return budget


def delete_guardian_budget(db: Session, user: User, budget_id: int) -> None:
    budget = db.query(BudgetRecord).filter(BudgetRecord.id == budget_id).first()
    if budget is None:
        raise FileNotFoundError("Budget not found.")
    if budget.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to delete this budget.")
    db.delete(budget)
    db.commit()


def _compute_forecast(
    amount_spent: Optional[float],
    daily_points: List[Tuple[str, float]],
    days_elapsed: int,
    days_in_month: int,
) -> Tuple[Optional[float], Optional[float], str, str]:
    """Transparent deterministic rolling-average / linear daily run-rate projection."""
    if amount_spent is None:
        return None, None, "unavailable", "Spend forecast unavailable because Cost Explorer data has not loaded."

    mtd_avg = amount_spent / max(days_elapsed, 1)
    recent_values = [amt for _, amt in daily_points[-7:]] if daily_points else []
    days_remaining = max(days_in_month - days_elapsed, 0)

    if len(recent_values) >= 3:
        rolling_7d_avg = sum(recent_values) / len(recent_values)
        forecast = round(amount_spent + rolling_7d_avg * days_remaining, 2)
        return (
            round(mtd_avg, 4),
            forecast,
            "rolling_7d_average",
            f"Rolling {len(recent_values)}-day average (${rolling_7d_avg:.2f}/day) projected over {days_remaining} remaining day(s) + ${amount_spent:.2f} MTD.",
        )

    forecast = round(mtd_avg * days_in_month, 2)
    return (
        round(mtd_avg, 4),
        forecast,
        "mtd_linear_run_rate",
        f"Month-to-date daily run rate (${mtd_avg:.2f}/day across {days_elapsed} elapsed day(s)) projected over {days_in_month} days.",
    )


def _build_forecast_series(
    today: date,
    days_in_month: int,
    daily_points: List[Tuple[str, float]],
    amount_spent: Optional[float],
    forecasted_eom: Optional[float],
    monthly_limit: float,
) -> List[DailyForecastPointOut]:
    if amount_spent is None:
        return []
    series: List[DailyForecastPointOut] = []
    cum = 0.0
    point_map = dict(daily_points)
    month_start = today.replace(day=1)
    anchor_val = round(amount_spent, 2)
    days_rem = max(days_in_month - today.day, 0)
    proj_step = ((forecasted_eom - anchor_val) / days_rem) if (forecasted_eom is not None and days_rem > 0) else 0.0

    for d_idx in range(1, days_in_month + 1):
        d_obj = month_start.replace(day=d_idx)
        d_str = d_obj.isoformat()
        if d_idx < today.day:
            if daily_points:
                cum += point_map.get(d_str, 0.0)
                actual_cum = round(cum, 2)
            else:
                actual_cum = round((amount_spent / max(today.day, 1)) * d_idx, 2)
            series.append(
                DailyForecastPointOut(
                    day=d_obj.strftime("%b %d"),
                    actual_cumulative_usd=actual_cum,
                    projected_cumulative_usd=None,
                    budget_limit_usd=monthly_limit,
                )
            )
        elif d_idx == today.day:
            series.append(
                DailyForecastPointOut(
                    day=d_obj.strftime("%b %d"),
                    actual_cumulative_usd=anchor_val,
                    projected_cumulative_usd=anchor_val,
                    budget_limit_usd=monthly_limit,
                )
            )
        else:
            proj_cum = round(anchor_val + proj_step * (d_idx - today.day), 2)
            series.append(
                DailyForecastPointOut(
                    day=d_obj.strftime("%b %d"),
                    actual_cumulative_usd=None,
                    projected_cumulative_usd=proj_cum,
                    budget_limit_usd=monthly_limit,
                )
            )
    return series


def get_guardian_overview(
    db: Session,
    user: User,
    demo: bool = False,
) -> GuardianOverviewResponse:
    """Evaluate all active Smart Budget Guardian budgets against live Cost Explorer or DEMO DATA."""
    today = date.today()
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    days_elapsed = max(today.day, 1)
    days_remaining = max(days_in_month - days_elapsed, 0)
    month_tag = today.strftime("%Y-%m")

    budgets = (
        db.query(BudgetRecord)
        .filter(BudgetRecord.user_id == user.id, BudgetRecord.is_active.is_(True))
        .order_by(BudgetRecord.created_at.asc())
        .all()
    )

    if demo:
        demo_costs = demo_service.get_demo_costs()
        demo_spend = float(demo_costs["current_month_spend"])
        demo_daily = [
            ((today - timedelta(days=6 - i)).isoformat(), round(demo_spend / 7.0 + (i % 3) * 1.1, 2))
            for i in range(7)
        ]
        target_list = budgets
        items: List[GuardianBudgetMonitoringOut] = []
        if not target_list:
            # Show read-only preview item when user has zero saved budgets in Demo Mode
            avg_d, fc, method, expl = _compute_forecast(demo_spend, demo_daily, days_elapsed, days_in_month)
            limit = 100.0
            pct = round((demo_spend / limit) * 100.0, 2)
            items.append(
                GuardianBudgetMonitoringOut(
                    id=0,
                    name="Demo Monthly Budget (Preview)",
                    aws_connection_id=None,
                    aws_account_label="DEMO DATA",
                    monthly_limit_usd=limit,
                    email_alerts_enabled=True,
                    in_app_alerts_enabled=True,
                    is_active=True,
                    amount_spent_usd=demo_spend,
                    remaining_budget_usd=round(limit - demo_spend, 2),
                    percentage_consumed=pct,
                    days_elapsed=days_elapsed,
                    days_remaining_in_period=days_remaining,
                    days_in_period=days_in_month,
                    average_daily_spending_usd=avg_d,
                    forecasted_eom_spend_usd=fc,
                    forecast_method=method,
                    forecast_explanation=f"DEMO DATA: {expl}",
                    data_origin="demo",
                    data_status="ok",
                    is_incomplete=True,
                    thresholds=[
                        GuardianThresholdStatusOut(threshold_pct=50.0, metric_type="ACTUAL", threshold_usd=50.0, triggered=pct >= 50),
                        GuardianThresholdStatusOut(threshold_pct=80.0, metric_type="ACTUAL", threshold_usd=80.0, triggered=pct >= 80),
                        GuardianThresholdStatusOut(threshold_pct=100.0, metric_type="ACTUAL", threshold_usd=100.0, triggered=pct >= 100),
                    ],
                    warnings=[
                        GuardianAlertWarningOut(
                            category="budget_threshold",
                            severity="warning",
                            title="DEMO DATA: 50% threshold crossed",
                            message=f"Simulated spend ${demo_spend:.2f} reached {pct:.1f}% of $100.00 preview limit.",
                        )
                    ],
                    forecast_series=_build_forecast_series(today, days_in_month, demo_daily, demo_spend, fc, limit),
                    created_at=today.isoformat(),
                    updated_at=today.isoformat(),
                )
            )
        else:
            for b in target_list:
                avg_d, fc, method, expl = _compute_forecast(demo_spend, demo_daily, days_elapsed, days_in_month)
                pct = round((demo_spend / b.monthly_limit_usd) * 100.0, 2) if b.monthly_limit_usd > 0 else 0.0
                thresh_outs = [
                    GuardianThresholdStatusOut(
                        id=t.id,
                        threshold_pct=t.threshold_pct,
                        metric_type=t.metric_type,
                        threshold_usd=round((t.threshold_pct / 100.0) * b.monthly_limit_usd, 2),
                        is_enabled=t.is_enabled,
                        triggered=(pct >= t.threshold_pct) if t.metric_type == "ACTUAL" else ((fc or 0) / b.monthly_limit_usd * 100 >= t.threshold_pct),
                    )
                    for t in sorted(b.thresholds, key=lambda x: x.threshold_pct)
                ]
                items.append(
                    GuardianBudgetMonitoringOut(
                        id=b.id,
                        name=b.name,
                        aws_connection_id=b.aws_connection_id,
                        aws_account_label="DEMO DATA",
                        monthly_limit_usd=b.monthly_limit_usd,
                        email_alerts_enabled=b.email_alerts_enabled,
                        in_app_alerts_enabled=b.in_app_alerts_enabled,
                        is_active=b.is_active,
                        amount_spent_usd=demo_spend,
                        remaining_budget_usd=round(b.monthly_limit_usd - demo_spend, 2),
                        percentage_consumed=pct,
                        days_elapsed=days_elapsed,
                        days_remaining_in_period=days_remaining,
                        days_in_period=days_in_month,
                        average_daily_spending_usd=avg_d,
                        forecasted_eom_spend_usd=fc,
                        forecast_method=method,
                        forecast_explanation=f"DEMO DATA: {expl}",
                        data_origin="demo",
                        data_status="ok",
                        is_incomplete=True,
                        thresholds=thresh_outs,
                        warnings=[],
                        forecast_series=_build_forecast_series(today, days_in_month, demo_daily, demo_spend, fc, b.monthly_limit_usd),
                        created_at=b.created_at.isoformat(),
                        updated_at=b.updated_at.isoformat(),
                    )
                )

        unread = db.query(NotificationRecord).filter(NotificationRecord.user_id == user.id, NotificationRecord.is_read.is_(False)).count()
        return GuardianOverviewResponse(
            status="ok",
            data_origin="demo",
            is_demo=True,
            is_incomplete=True,
            incomplete_notice="DEMO DATA: Showing simulated monthly spending against Budget Guardian thresholds.",
            budgets=items,
            unread_notifications=unread,
        )

    # Real AWS evaluation per distinct connection_id
    spend_cache_by_conn: Dict[Optional[int], Tuple[str, str, Optional[float], List[Tuple[str, float]], Optional[str]]] = {}
    mom_cache_by_conn: Dict[Optional[int], list] = {}

    def _fetch_conn_spend(conn_id: Optional[int]):
        if conn_id in spend_cache_by_conn:
            return spend_cache_by_conn[conn_id]
        monthly = get_cost_analysis(db, user, granularity="MONTHLY", connection_id=conn_id)
        if monthly.data_origin == "unavailable":
            res = ("unavailable", monthly.status, None, [], monthly.message)
            spend_cache_by_conn[conn_id] = res
            return res
        cur_start = today.replace(day=1).isoformat()
        tomorrow = (today + timedelta(days=1)).isoformat()
        daily_resp = get_cost_analysis(db, user, granularity="DAILY", start_date=cur_start, end_date=tomorrow, connection_id=conn_id)
        daily_pts = [(pt.period_start, float(pt.amount)) for pt in daily_resp.trends]
        res = (monthly.data_origin, monthly.status, monthly.current_month_spend, daily_pts, monthly.message)
        spend_cache_by_conn[conn_id] = res
        mom_cache_by_conn[conn_id] = _get_service_mom_deltas(db, user, conn_id)
        return res

    conns_by_id = {
        c.id: c
        for c in db.query(AWSConnection).filter(AWSConnection.user_id == user.id).all()
    }

    items = []
    agg_origin = "aws_live" if budgets else "unavailable"
    agg_status = "ok" if budgets else "empty"
    incomplete_msg = (
        f"Month-to-date window reflects day 1 to day {today.day} ({today.strftime('%B %Y')}). "
        "AWS Cost Explorer billing data may lag up to 24 hours."
    )

    for b in budgets:
        origin, st, spent, daily_pts, msg = _fetch_conn_spend(b.aws_connection_id)
        if origin == "unavailable":
            agg_origin = "unavailable"
            incomplete_msg = msg or incomplete_msg

        conn_obj = conns_by_id.get(b.aws_connection_id) if b.aws_connection_id else None
        acct_label = f"AWS {mask_account_id(conn_obj.aws_account_id)} ({conn_obj.region})" if conn_obj else "Primary Connected AWS Account"

        avg_d, fc, method, expl = _compute_forecast(spent, daily_pts, days_elapsed, days_in_month)
        pct = round((spent / b.monthly_limit_usd) * 100.0, 2) if (spent is not None and b.monthly_limit_usd > 0) else None
        remaining = round(b.monthly_limit_usd - spent, 2) if spent is not None else None

        warnings: List[GuardianAlertWarningOut] = []
        thresh_outs: List[GuardianThresholdStatusOut] = []

        for t in sorted(b.thresholds, key=lambda x: x.threshold_pct):
            thresh_usd = round((t.threshold_pct / 100.0) * b.monthly_limit_usd, 2)
            triggered = False
            if t.is_enabled:
                if t.metric_type == "ACTUAL" and pct is not None and pct >= t.threshold_pct:
                    triggered = True
                elif t.metric_type == "FORECASTED" and fc is not None and b.monthly_limit_usd > 0:
                    fc_pct = (fc / b.monthly_limit_usd) * 100.0
                    triggered = fc_pct >= t.threshold_pct

            thresh_outs.append(
                GuardianThresholdStatusOut(
                    id=t.id,
                    threshold_pct=t.threshold_pct,
                    metric_type=t.metric_type,
                    threshold_usd=thresh_usd,
                    is_enabled=t.is_enabled,
                    triggered=triggered,
                )
            )
            if triggered:
                sev = "critical" if t.threshold_pct >= 100.0 else ("warning" if t.threshold_pct >= 80.0 else "info")
                title = f"{b.name}: {t.threshold_pct:.0f}% {t.metric_type.lower()} threshold crossed"
                detail = (
                    f"Month-to-date spend (${spent:.2f}) has reached {pct:.1f}% of your ${b.monthly_limit_usd:.2f} monthly budget."
                    if t.metric_type == "ACTUAL" and spent is not None and pct is not None
                    else f"Projected EOM spend (${fc:.2f}) exceeds {t.threshold_pct:.0f}% (${thresh_usd:.2f}) of budget."
                )
                warnings.append(GuardianAlertWarningOut(category="budget_threshold", severity=sev, title=title, message=detail))
                _emit_notification_once(
                    db,
                    user.id,
                    b,
                    "budget_threshold",
                    sev,
                    title,
                    detail,
                    dedupe_key=f"thresh:{b.id}:{month_tag}:{t.metric_type}:{int(t.threshold_pct)}",
                    evidence={"spent_usd": spent, "limit_usd": b.monthly_limit_usd, "pct": pct},
                )

        # Predictive Warning: Forecast exceeds 100% budget
        if fc is not None and fc > b.monthly_limit_usd:
            over_amt = round(fc - b.monthly_limit_usd, 2)
            w_title = f"{b.name}: Projected to exceed budget by ${over_amt:.2f}"
            w_msg = f"Based on {method.replace('_', ' ')}, EOM spend is projected at ${fc:.2f} vs ${b.monthly_limit_usd:.2f} cap."
            warnings.append(GuardianAlertWarningOut(category="forecast_warning", severity="critical", title=w_title, message=w_msg))
            _emit_notification_once(
                db,
                user.id,
                b,
                "forecast_warning",
                "critical",
                w_title,
                w_msg,
                dedupe_key=f"forecast:{b.id}:{month_tag}",
                evidence={"forecast_usd": fc, "limit_usd": b.monthly_limit_usd},
            )

        # Predictive Warning: Unusual daily spend spike (>1.75x rolling baseline & >=$0.50)
        if len(daily_pts) >= 4:
            baseline = sum(v for _, v in daily_pts[:-1]) / len(daily_pts[:-1])
            latest_day, latest_val = daily_pts[-1]
            if baseline > 0 and latest_val >= baseline * 1.75 and (latest_val - baseline) >= 0.50:
                s_title = f"{b.name}: Daily spend spike detected ({latest_day})"
                s_msg = f"Daily spend on {latest_day} hit ${latest_val:.2f}, above prior daily average ${baseline:.2f}."
                warnings.append(GuardianAlertWarningOut(category="spend_anomaly", severity="warning", title=s_title, message=s_msg))
                _emit_notification_once(
                    db,
                    user.id,
                    b,
                    "spend_anomaly",
                    "warning",
                    s_title,
                    s_msg,
                    dedupe_key=f"spike:{b.id}:{latest_day}",
                    evidence={"day": latest_day, "spend": latest_val, "baseline": round(baseline, 2)},
                )

        # Predictive Warning: Service growth > 50% of MoM increase
        deltas = mom_cache_by_conn.get(b.aws_connection_id, [])
        pos_deltas = [d for d in deltas if d.delta_usd > 0]
        total_pos_growth = sum(d.delta_usd for d in pos_deltas)
        if pos_deltas and total_pos_growth >= 1.0:
            top_d = pos_deltas[0]
            share = (top_d.delta_usd / total_pos_growth) * 100.0
            if share >= 50.0 and top_d.delta_usd >= 1.0:
                g_title = f"{b.name}: {top_d.service} drives {share:.0f}% of cost growth"
                g_msg = f"{top_d.service} increased by +${top_d.delta_usd:.2f} MoM (${top_d.previous_month_usd:.2f} -> ${top_d.current_month_usd:.2f})."
                warnings.append(GuardianAlertWarningOut(category="service_growth", severity="warning", title=g_title, message=g_msg))
                _emit_notification_once(
                    db,
                    user.id,
                    b,
                    "service_growth",
                    "warning",
                    g_title,
                    g_msg,
                    dedupe_key=f"svc_growth:{b.id}:{month_tag}:{top_d.service[:40]}",
                    evidence={"service": top_d.service, "delta_usd": top_d.delta_usd, "share_pct": round(share, 1)},
                )

        items.append(
            GuardianBudgetMonitoringOut(
                id=b.id,
                name=b.name,
                aws_connection_id=b.aws_connection_id,
                aws_account_label=acct_label,
                monthly_limit_usd=b.monthly_limit_usd,
                email_alerts_enabled=b.email_alerts_enabled,
                in_app_alerts_enabled=b.in_app_alerts_enabled,
                is_active=b.is_active,
                amount_spent_usd=spent,
                remaining_budget_usd=remaining,
                percentage_consumed=pct,
                days_elapsed=days_elapsed,
                days_remaining_in_period=days_remaining,
                days_in_period=days_in_month,
                average_daily_spending_usd=avg_d,
                forecasted_eom_spend_usd=fc,
                forecast_method=method,
                forecast_explanation=expl,
                data_origin=origin,
                data_status=st,
                is_incomplete=True,
                thresholds=thresh_outs,
                warnings=warnings,
                forecast_series=_build_forecast_series(today, days_in_month, daily_pts, spent, fc, b.monthly_limit_usd),
                created_at=b.created_at.isoformat(),
                updated_at=b.updated_at.isoformat(),
            )
        )

    db.commit()
    unread = db.query(NotificationRecord).filter(NotificationRecord.user_id == user.id, NotificationRecord.is_read.is_(False)).count()

    return GuardianOverviewResponse(
        status=agg_status if budgets else "empty",
        data_origin=agg_origin if budgets else "unavailable",
        is_demo=False,
        is_incomplete=True,
        incomplete_notice=incomplete_msg,
        budgets=items,
        unread_notifications=unread,
    )


def list_notifications(db: Session, user: User, limit: int = 50) -> NotificationFeedOut:
    rows = (
        db.query(NotificationRecord)
        .filter(NotificationRecord.user_id == user.id)
        .order_by(NotificationRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    unread = (
        db.query(NotificationRecord)
        .filter(NotificationRecord.user_id == user.id, NotificationRecord.is_read.is_(False))
        .count()
    )
    return NotificationFeedOut(
        unread_count=unread,
        items=[
            NotificationOut(
                id=r.id,
                budget_id=r.budget_id,
                aws_connection_id=r.aws_connection_id,
                category=r.category,
                severity=r.severity,
                title=r.title,
                message=r.message,
                is_read=r.is_read,
                created_at=r.created_at.isoformat(),
            )
            for r in rows
        ],
    )


def mark_notification_read(db: Session, user: User, notification_id: int) -> NotificationOut:
    row = db.query(NotificationRecord).filter(NotificationRecord.id == notification_id).first()
    if row is None:
        raise FileNotFoundError("Notification not found.")
    if row.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to modify this notification.")
    row.is_read = True
    db.commit()
    db.refresh(row)
    return NotificationOut(
        id=row.id,
        budget_id=row.budget_id,
        aws_connection_id=row.aws_connection_id,
        category=row.category,
        severity=row.severity,
        title=row.title,
        message=row.message,
        is_read=row.is_read,
        created_at=row.created_at.isoformat(),
    )


def mark_all_notifications_read(db: Session, user: User) -> int:
    updated = (
        db.query(NotificationRecord)
        .filter(NotificationRecord.user_id == user.id, NotificationRecord.is_read.is_(False))
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return int(updated)
