"""Architecture Cost Twin: visual architecture planning, pricing engine, suggestions & planned-vs-actual tracking."""

from datetime import date, datetime, timedelta, timezone
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.db.models import (
    ArchitectureActualComparison,
    ArchitectureComponent,
    ArchitectureConnection,
    ArchitectureCostEstimate,
    ArchitectureEstimateAssumption,
    ArchitectureProject,
    AWSConnection,
    User,
)
from app.schemas.architecture import (
    ArchCatalogResponse,
    ArchCompareConfigsRequest,
    ArchCompareConfigsResponse,
    ArchComponentIn,
    ArchComponentOut,
    ArchConnectionOut,
    ArchEstimateRequest,
    ArchProjectCreate,
    ArchProjectDetailOut,
    ArchProjectSummaryOut,
    ArchProjectUpdate,
    ArchServiceTemplateOut,
    ArchitectureEstimateResponse,
    ArchitectureSuggestionOut,
    ComponentCostLineOut,
    PlannedVsActualRequest,
    PlannedVsActualResponse,
    ServiceComparisonRowOut,
)
from app.services import demo_service
from app.services.aws_client import (
    ConnectionAccessDeniedError,
    classify_aws_error,
    get_customer_context,
    get_platform_client,
    utcnow,
    utcnow_iso,
)
from app.services.cost_explorer_service import get_cost_analysis


logger = logging.getLogger("cloudpulse.architecture")

FALLBACK_PRICING_UPDATED = "2025-12-01"

REGION_LOCATIONS = {
    "ap-south-1": "Asia Pacific (Mumbai)",
    "us-east-1": "US East (N. Virginia)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "EU (Ireland)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
}

REGION_COST_FACTOR = {
    "us-east-1": 1.00,
    "us-west-2": 1.00,
    "ap-south-1": 1.07,
    "eu-west-1": 1.11,
    "ap-southeast-1": 1.12,
}

# Fallback reference prices (USD, us-east-1 baseline scaled by region factor when Pricing API is unreachable)
BASE_EC2_HOURLY = {
    "t4g.micro": 0.0084,
    "t4g.small": 0.0168,
    "t4g.medium": 0.0336,
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "t2.micro": 0.0116,
    "m6i.large": 0.0960,
    "c7i-flex.large": 0.0804,
}

OS_MULTIPLIER = {
    "Linux": 1.0,
    "Windows": 1.85,
}

PRICING_MODEL_MULTIPLIER = {
    "On-Demand": 1.0,
    "1-Yr Savings Plan": 0.68,
    "3-Yr Savings Plan": 0.50,
    "Spot (Est.)": 0.35,
}

BASE_EBS_GB_MONTH = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io2": 0.125,
    "st1": 0.045,
    "sc1": 0.015,
}

BASE_S3_GB_MONTH = {
    "STANDARD": 0.023,
    "STANDARD_IA": 0.0125,
    "INTELLIGENT_TIERING": 0.023,
    "GLACIER_IR": 0.004,
}

BASE_RDS_HOURLY = {
    "db.t4g.micro": 0.016,
    "db.t4g.small": 0.032,
    "db.t3.micro": 0.017,
    "db.t3.small": 0.034,
    "db.t3.medium": 0.068,
    "db.m6i.large": 0.178,
}

# In-memory short TTL cache for live AWS Price List Query API results
_pricing_cache_lock = threading.Lock()
_pricing_cache: Dict[str, Tuple[float, float]] = {}  # key -> (usd_rate, expires_epoch)


def _get_cached_price(key: str) -> Optional[float]:
    now = time.time()
    with _pricing_cache_lock:
        entry = _pricing_cache.get(key)
        if entry and entry[1] > now:
            return entry[0]
        if entry:
            _pricing_cache.pop(key, None)
    return None


def _set_cached_price(key: str, rate: float, ttl_sec: int = 3600) -> None:
    with _pricing_cache_lock:
        _pricing_cache[key] = (rate, time.time() + ttl_sec)


def _lookup_aws_pricing_ec2(instance_type: str, operating_system: str, region: str) -> Optional[float]:
    location = REGION_LOCATIONS.get(region)
    if not location:
        return None
    cache_key = f"ec2:{region}:{instance_type}:{operating_system}"
    cached = _get_cached_price(cache_key)
    if cached is not None:
        return cached
    try:
        pricing = get_platform_client("pricing", region="us-east-1")
        resp = pricing.get_products(
            ServiceCode="AmazonEC2",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": operating_system},
                {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
            ],
            MaxResults=1,
        )
        for item_str in resp.get("PriceList", []):
            item = json.loads(item_str)
            on_demand = item.get("terms", {}).get("OnDemand", {})
            for term in on_demand.values():
                for dim in term.get("priceDimensions", {}).values():
                    usd = dim.get("pricePerUnit", {}).get("USD")
                    if usd is not None and float(usd) > 0:
                        rate = float(usd)
                        _set_cached_price(cache_key, rate)
                        return rate
    except Exception as exc:
        logger.debug("Pricing API unavailable for EC2 %s in %s: %s", instance_type, region, exc)
    return None


def _lookup_aws_pricing_rds(instance_class: str, engine: str, multi_az: bool, region: str) -> Optional[float]:
    location = REGION_LOCATIONS.get(region)
    if not location:
        return None
    deploy_option = "Multi-AZ" if multi_az else "Single-AZ"
    db_engine = "MySQL" if "mysql" in engine.lower() else ("PostgreSQL" if "postgres" in engine.lower() else "PostgreSQL")
    cache_key = f"rds:{region}:{instance_class}:{db_engine}:{deploy_option}"
    cached = _get_cached_price(cache_key)
    if cached is not None:
        return cached
    try:
        pricing = get_platform_client("pricing", region="us-east-1")
        resp = pricing.get_products(
            ServiceCode="AmazonRDS",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_class},
                {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                {"Type": "TERM_MATCH", "Field": "databaseEngine", "Value": db_engine},
                {"Type": "TERM_MATCH", "Field": "deploymentOption", "Value": deploy_option},
            ],
            MaxResults=1,
        )
        for item_str in resp.get("PriceList", []):
            item = json.loads(item_str)
            on_demand = item.get("terms", {}).get("OnDemand", {})
            for term in on_demand.values():
                for dim in term.get("priceDimensions", {}).values():
                    usd = dim.get("pricePerUnit", {}).get("USD")
                    if usd is not None and float(usd) > 0:
                        rate = float(usd)
                        _set_cached_price(cache_key, rate)
                        return rate
    except Exception as exc:
        logger.debug("Pricing API unavailable for RDS %s in %s: %s", instance_class, region, exc)
    return None


def get_architecture_catalog() -> ArchCatalogResponse:
    """Return all supported AWS architecture components and their configurable specification fields."""
    services = [
        ArchServiceTemplateOut(
            service_type="ec2",
            display_name="Amazon EC2",
            category="Compute",
            description="Virtual servers with configurable instance family, OS, runtime hours, pricing model, and root EBS.",
            default_config={
                "instance_family": "t3",
                "instance_type": "t3.small",
                "count": 1,
                "operating_system": "Linux",
                "hours_per_month": 730,
                "storage_gb": 20,
                "storage_type": "gp3",
                "pricing_model": "On-Demand",
                "data_transfer_out_gb": 10,
            },
            fields=[
                {"key": "instance_type", "label": "Instance Type", "type": "select", "options": list(BASE_EC2_HOURLY.keys())},
                {"key": "count", "label": "Instance Count", "type": "number", "min": 1, "max": 200},
                {"key": "operating_system", "label": "Operating System", "type": "select", "options": ["Linux", "Windows"]},
                {"key": "hours_per_month", "label": "Hours / Month", "type": "number", "min": 1, "max": 744},
                {"key": "storage_gb", "label": "Root EBS (GB)", "type": "number", "min": 8, "max": 16000},
                {"key": "storage_type", "label": "EBS Type", "type": "select", "options": ["gp3", "gp2", "io2"]},
                {"key": "pricing_model", "label": "Pricing Model", "type": "select", "options": list(PRICING_MODEL_MULTIPLIER.keys())},
                {"key": "data_transfer_out_gb", "label": "Egress Transfer (GB)", "type": "number", "min": 0, "max": 50000},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="s3",
            display_name="Amazon S3",
            category="Storage",
            description="Object storage with storage class, GET/PUT request estimates, and internet egress.",
            default_config={
                "storage_gb": 100,
                "storage_class": "STANDARD",
                "monthly_get_requests": 50000,
                "monthly_put_requests": 10000,
                "data_transfer_out_gb": 20,
            },
            fields=[
                {"key": "storage_gb", "label": "Storage (GB)", "type": "number", "min": 0, "max": 500000},
                {"key": "storage_class", "label": "Storage Class", "type": "select", "options": list(BASE_S3_GB_MONTH.keys())},
                {"key": "monthly_get_requests", "label": "GET Requests / Mo", "type": "number", "min": 0, "max": 100000000},
                {"key": "monthly_put_requests", "label": "PUT/POST Requests / Mo", "type": "number", "min": 0, "max": 100000000},
                {"key": "data_transfer_out_gb", "label": "Egress Transfer (GB)", "type": "number", "min": 0, "max": 50000},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="rds",
            display_name="Amazon RDS",
            category="Database",
            description="Managed relational database with engine, instance class, Multi-AZ toggle, and storage.",
            default_config={
                "engine": "PostgreSQL",
                "instance_class": "db.t4g.micro",
                "deployment_type": "production",
                "multi_az": False,
                "storage_gb": 20,
                "hours_per_month": 730,
            },
            fields=[
                {"key": "engine", "label": "Database Engine", "type": "select", "options": ["PostgreSQL", "MySQL", "MariaDB"]},
                {"key": "instance_class", "label": "Instance Class", "type": "select", "options": list(BASE_RDS_HOURLY.keys())},
                {"key": "deployment_type", "label": "Workload Tier", "type": "select", "options": ["production", "staging", "development"]},
                {"key": "multi_az", "label": "Multi-AZ High Availability", "type": "boolean"},
                {"key": "storage_gb", "label": "Allocated Storage (GB)", "type": "number", "min": 20, "max": 65536},
                {"key": "hours_per_month", "label": "Hours / Month", "type": "number", "min": 1, "max": 744},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="lambda",
            display_name="AWS Lambda",
            category="Serverless",
            description="Event-driven serverless compute billed by invocations, duration, memory, and architecture.",
            default_config={
                "monthly_invocations": 1000000,
                "avg_duration_ms": 200,
                "memory_mb": 512,
                "architecture": "arm64",
            },
            fields=[
                {"key": "monthly_invocations", "label": "Invocations / Mo", "type": "number", "min": 0, "max": 500000000},
                {"key": "avg_duration_ms", "label": "Avg Duration (ms)", "type": "number", "min": 1, "max": 900000},
                {"key": "memory_mb", "label": "Memory (MB)", "type": "select", "options": [128, 256, 512, 1024, 2048, 4096]},
                {"key": "architecture", "label": "Architecture", "type": "select", "options": ["arm64", "x86_64"]},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="ebs",
            display_name="Amazon EBS",
            category="Block Storage",
            description="Persistent block storage volumes with provisioned GB, type, IOPS, and throughput.",
            default_config={
                "volume_type": "gp3",
                "size_gb": 50,
                "count": 1,
                "iops": 3000,
                "throughput_mbps": 125,
            },
            fields=[
                {"key": "volume_type", "label": "Volume Type", "type": "select", "options": list(BASE_EBS_GB_MONTH.keys())},
                {"key": "size_gb", "label": "Size per Volume (GB)", "type": "number", "min": 1, "max": 16384},
                {"key": "count", "label": "Volume Count", "type": "number", "min": 1, "max": 100},
                {"key": "iops", "label": "Provisioned IOPS", "type": "number", "min": 100, "max": 64000},
                {"key": "throughput_mbps", "label": "Throughput (MB/s)", "type": "number", "min": 125, "max": 1000},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="alb",
            display_name="Application Load Balancer",
            category="Networking",
            description="Layer-7 HTTP/HTTPS load balancer priced by hourly uptime and average LCU consumption.",
            default_config={
                "count": 1,
                "hours_per_month": 730,
                "avg_lcu": 1.0,
                "data_processed_gb": 50,
            },
            fields=[
                {"key": "count", "label": "ALB Count", "type": "number", "min": 1, "max": 20},
                {"key": "hours_per_month", "label": "Hours / Month", "type": "number", "min": 1, "max": 744},
                {"key": "avg_lcu", "label": "Avg LCU / Hour", "type": "number", "min": 0.1, "max": 500},
                {"key": "data_processed_gb", "label": "Data Processed (GB)", "type": "number", "min": 0, "max": 100000},
            ],
        ),
        ArchServiceTemplateOut(
            service_type="cloudfront",
            display_name="Amazon CloudFront",
            category="Edge / CDN",
            description="Global edge CDN with regional price class, monthly HTTPS requests, and data transfer out.",
            default_config={
                "data_transfer_out_gb": 100,
                "monthly_requests_millions": 2.0,
                "price_class": "PriceClass_All",
            },
            fields=[
                {"key": "data_transfer_out_gb", "label": "Data Transfer Out (GB)", "type": "number", "min": 0, "max": 500000},
                {"key": "monthly_requests_millions", "label": "Requests (Millions/Mo)", "type": "number", "min": 0, "max": 10000},
                {"key": "price_class", "label": "Price Class", "type": "select", "options": ["PriceClass_All", "PriceClass_200", "PriceClass_100"]},
            ],
        ),
    ]
    return ArchCatalogResponse(
        regions=list(REGION_LOCATIONS.keys()),
        services=services,
        pricing_note=(
            "CloudPulse queries AWS Price List API (us-east-1) for EC2/RDS rates where reachable and labels "
            f"reference fallback estimates clearly (fallback catalog updated {FALLBACK_PRICING_UPDATED}). "
            "Estimates never represent actual AWS billing."
        ),
    )


def _estimate_component(comp: ArchComponentIn) -> Tuple[ComponentCostLineOut, List[ArchitectureSuggestionOut]]:
    cfg = comp.config or {}
    region = comp.region or "ap-south-1"
    reg_factor = REGION_COST_FACTOR.get(region, 1.07)
    now_date = utcnow().strftime("%Y-%m-%d")
    assumptions: List[str] = []
    suggestions: List[ArchitectureSuggestionOut] = []

    compute_usd = 0.0
    storage_usd = 0.0
    requests_usd = 0.0
    transfer_usd = 0.0
    pricing_source = "fallback_estimate"
    last_updated = FALLBACK_PRICING_UPDATED

    if comp.service_type == "ec2":
        itype = str(cfg.get("instance_type") or "t3.small")
        os_name = str(cfg.get("operating_system") or "Linux")
        count = max(1, int(cfg.get("count") or 1))
        hours = min(744.0, max(1.0, float(cfg.get("hours_per_month") or 730)))
        storage_gb = max(0.0, float(cfg.get("storage_gb") or 20))
        storage_type = str(cfg.get("storage_type") or "gp3")
        pricing_model = str(cfg.get("pricing_model") or "On-Demand")
        egress_gb = max(0.0, float(cfg.get("data_transfer_out_gb") or 0))

        live_rate = _lookup_aws_pricing_ec2(itype, os_name, region)
        if live_rate is not None:
            on_demand_hr = live_rate
            pricing_source = "aws_pricing_api"
            last_updated = now_date
            assumptions.append(f"Base {itype} ({os_name}) rate ${on_demand_hr:.4f}/hr fetched from AWS Price List API for {region}.")
        else:
            base_hr = BASE_EC2_HOURLY.get(itype, 0.025)
            on_demand_hr = base_hr * reg_factor * OS_MULTIPLIER.get(os_name, 1.0)
            assumptions.append(
                f"Base {itype} ({os_name}) rate ${on_demand_hr:.4f}/hr uses labeled fallback estimate for {region} (updated {FALLBACK_PRICING_UPDATED})."
            )

        pm_mult = PRICING_MODEL_MULTIPLIER.get(pricing_model, 1.0)
        compute_usd = on_demand_hr * pm_mult * hours * count
        ebs_rate = BASE_EBS_GB_MONTH.get(storage_type, 0.08) * reg_factor
        storage_usd = ebs_rate * storage_gb * count
        transfer_usd = max(0.0, egress_gb - 100.0) * (0.109 if region == "ap-south-1" else 0.09)
        assumptions.append(f"Runtime: {count} instance(s) x {hours:.0f} hrs/mo under {pricing_model}.")
        assumptions.append(f"Attached storage: {storage_gb:.0f} GB {storage_type} per instance (~${ebs_rate:.3f}/GB-mo). First 100 GB/mo free-tier egress assumed for internet transfer.")

        # Suggestions for EC2
        if itype.startswith("t3.") and os_name == "Linux":
            alt_type = itype.replace("t3.", "t4g.")
            alt_hr = BASE_EC2_HOURLY.get(alt_type, on_demand_hr * 0.8) * reg_factor * pm_mult
            alt_compute = alt_hr * hours * count
            delta = round(compute_usd - alt_compute, 2)
            if delta > 0.5:
                suggestions.append(
                    ArchitectureSuggestionOut(
                        suggestion_id=f"{comp.node_key}-graviton",
                        node_key=comp.node_key,
                        service_type="ec2",
                        title=f"Switch {comp.label} from {itype} to Graviton {alt_type}",
                        current_config=f"{count}x {itype} ({os_name})",
                        suggested_config=f"{count}x {alt_type} (ARM64 Linux)",
                        estimated_monthly_delta_usd=round(-delta, 2),
                        potential_savings_pct=round((delta / max(compute_usd + storage_usd, 0.01)) * 100.0, 1),
                        trade_offs="Requires ARM64-compatible AMIs and containers/packages.",
                        confidence="High",
                        assumptions=[f"Assumes identical {hours:.0f} hrs/mo runtime and root EBS volume."],
                    )
                )
        if storage_type == "gp2" and storage_gb > 0:
            gp3_save = round((BASE_EBS_GB_MONTH["gp2"] - BASE_EBS_GB_MONTH["gp3"]) * reg_factor * storage_gb * count, 2)
            suggestions.append(
                ArchitectureSuggestionOut(
                    suggestion_id=f"{comp.node_key}-ebs-gp3",
                    node_key=comp.node_key,
                    service_type="ec2",
                    title=f"Migrate {comp.label} root volume from gp2 to gp3",
                    current_config=f"{storage_gb:.0f} GB gp2",
                    suggested_config=f"{storage_gb:.0f} GB gp3 (3000 baseline IOPS)",
                    estimated_monthly_delta_usd=round(-gp3_save, 2),
                    potential_savings_pct=round((gp3_save / max(compute_usd + storage_usd, 0.01)) * 100.0, 1),
                    trade_offs="Online EBS modification with no instance downtime; delivers consistent 3000 IOPS baseline.",
                    confidence="High",
                    assumptions=["Volume remains within 3000 IOPS / 125 MBps free gp3 baseline."],
                )
            )
        if hours >= 700 and compute_usd >= 12.0 and count == 1:
            # Suggest Lambda evaluation for bursty workloads
            lambda_equiv = 1.50
            if compute_usd > lambda_equiv + 5:
                suggestions.append(
                    ArchitectureSuggestionOut(
                        suggestion_id=f"{comp.node_key}-lambda-eval",
                        node_key=comp.node_key,
                        service_type="ec2",
                        title=f"Evaluate serverless AWS Lambda vs always-on {comp.label}",
                        current_config=f"{count}x {itype} running {hours:.0f} hrs/mo",
                        suggested_config="AWS Lambda (~500k invocations/mo @ 200ms, 512MB)",
                        estimated_monthly_delta_usd=round(-(compute_usd - lambda_equiv), 2),
                        potential_savings_pct=round(((compute_usd - lambda_equiv) / max(compute_usd, 0.01)) * 100.0, 1),
                        trade_offs="Beneficial only if workload is intermittent/HTTP-bursty rather than continuous stateful compute.",
                        confidence="Medium",
                        assumptions=["Assumes workload fits 15-min Lambda timeout and <500k requests/month."],
                    )
                )

    elif comp.service_type == "s3":
        gb = max(0.0, float(cfg.get("storage_gb") or 0))
        sclass = str(cfg.get("storage_class") or "STANDARD")
        gets = max(0.0, float(cfg.get("monthly_get_requests") or 0))
        puts = max(0.0, float(cfg.get("monthly_put_requests") or 0))
        egress = max(0.0, float(cfg.get("data_transfer_out_gb") or 0))

        rate = BASE_S3_GB_MONTH.get(sclass, 0.023) * reg_factor
        storage_usd = gb * rate
        requests_usd = (gets / 1000.0) * 0.0004 + (puts / 1000.0) * 0.005
        transfer_usd = max(0.0, egress - 100.0) * (0.109 if region == "ap-south-1" else 0.09)
        assumptions.append(f"S3 {sclass} storage estimated at ${rate:.4f}/GB-mo for {gb:.0f} GB in {region} (fallback catalog {FALLBACK_PRICING_UPDATED}).")
        assumptions.append(f"Request pricing: $0.0004/1k GET ({int(gets):,}) and $0.005/1k PUT ({int(puts):,}).")

        if sclass == "STANDARD" and gb >= 50:
            ia_rate = BASE_S3_GB_MONTH["STANDARD_IA"] * reg_factor
            save = round((rate - ia_rate) * gb, 2)
            suggestions.append(
                ArchitectureSuggestionOut(
                    suggestion_id=f"{comp.node_key}-s3-ia",
                    node_key=comp.node_key,
                    service_type="s3",
                    title=f"Transition infrequent objects in {comp.label} to S3 Standard-IA",
                    current_config=f"{gb:.0f} GB on S3 STANDARD",
                    suggested_config=f"{gb:.0f} GB on S3 STANDARD_IA or Lifecycle Policy",
                    estimated_monthly_delta_usd=round(-save, 2),
                    potential_savings_pct=round((save / max(storage_usd + requests_usd + transfer_usd, 0.01)) * 100.0, 1),
                    trade_offs="Standard-IA charges a 30-day minimum storage duration and per-GB retrieval fee.",
                    confidence="Medium",
                    assumptions=["Assumes objects are >128 KB and accessed infrequently (<once/month)."],
                )
            )

    elif comp.service_type == "rds":
        engine = str(cfg.get("engine") or "PostgreSQL")
        iclass = str(cfg.get("instance_class") or "db.t4g.micro")
        deploy = str(cfg.get("deployment_type") or "production")
        multi_az = bool(cfg.get("multi_az", False))
        sgb = max(20.0, float(cfg.get("storage_gb") or 20))
        hours = min(744.0, max(1.0, float(cfg.get("hours_per_month") or 730)))

        live_rate = _lookup_aws_pricing_rds(iclass, engine, multi_az, region)
        if live_rate is not None:
            hr_rate = live_rate
            pricing_source = "aws_pricing_api"
            last_updated = now_date
            assumptions.append(f"RDS {iclass} ({engine}, {'Multi-AZ' if multi_az else 'Single-AZ'}) rate ${hr_rate:.4f}/hr fetched from AWS Price List API for {region}.")
        else:
            hr_rate = BASE_RDS_HOURLY.get(iclass, 0.034) * reg_factor * (2.0 if multi_az else 1.0)
            assumptions.append(f"RDS {iclass} rate ${hr_rate:.4f}/hr uses labeled fallback estimate for {region} (updated {FALLBACK_PRICING_UPDATED}).")

        compute_usd = hr_rate * hours
        storage_rate = 0.115 * reg_factor * (2.0 if multi_az else 1.0)
        storage_usd = sgb * storage_rate
        assumptions.append(f"RDS GP2/GP3 storage: {sgb:.0f} GB ({'doubled for Multi-AZ standby' if multi_az else 'Single-AZ'}).")

        if multi_az and deploy in {"development", "staging"}:
            single_save = round((compute_usd + storage_usd) * 0.5, 2)
            suggestions.append(
                ArchitectureSuggestionOut(
                    suggestion_id=f"{comp.node_key}-rds-singleaz",
                    node_key=comp.node_key,
                    service_type="rds",
                    title=f"Disable Multi-AZ on non-production RDS ({comp.label})",
                    current_config=f"{iclass} Multi-AZ ({deploy})",
                    suggested_config=f"{iclass} Single-AZ",
                    estimated_monthly_delta_usd=round(-single_save, 2),
                    potential_savings_pct=50.0,
                    trade_offs="Removes automatic synchronous standby failover (~60s SLA risk); suitable for dev/staging only.",
                    confidence="High",
                    assumptions=[f"Workload tier marked as '{deploy}'."],
                )
            )
        elif iclass.startswith("db.t3."):
            alt_cls = iclass.replace("db.t3.", "db.t4g.")
            alt_hr = BASE_RDS_HOURLY.get(alt_cls, hr_rate * 0.9) * reg_factor * (2.0 if multi_az else 1.0)
            save = round((hr_rate - alt_hr) * hours, 2)
            if save > 0.5:
                suggestions.append(
                    ArchitectureSuggestionOut(
                        suggestion_id=f"{comp.node_key}-rds-graviton",
                        node_key=comp.node_key,
                        service_type="rds",
                        title=f"Migrate RDS {comp.label} to Graviton {alt_cls}",
                        current_config=iclass,
                        suggested_config=alt_cls,
                        estimated_monthly_delta_usd=round(-save, 2),
                        potential_savings_pct=round((save / max(compute_usd + storage_usd, 0.01)) * 100.0, 1),
                        trade_offs="Minimal downtime during RDS instance modification maintenance window.",
                        confidence="High",
                        assumptions=["Engine version supports Graviton2 (PostgreSQL 12+, MySQL 8.0+)."],
                    )
                )

    elif comp.service_type == "lambda":
        inv = max(0.0, float(cfg.get("monthly_invocations") or 0))
        dur_ms = max(1.0, float(cfg.get("avg_duration_ms") or 200))
        mem_mb = max(128.0, float(cfg.get("memory_mb") or 512))
        arch = str(cfg.get("architecture") or "arm64")

        gb_seconds = inv * (dur_ms / 1000.0) * (mem_mb / 1024.0)
        gb_sec_rate = 0.0000133334 if arch == "arm64" else 0.0000166667
        billable_gb_sec = max(0.0, gb_seconds - 400_000.0)
        billable_req = max(0.0, inv - 1_000_000.0)
        compute_usd = billable_gb_sec * gb_sec_rate * reg_factor
        requests_usd = (billable_req / 1_000_000.0) * 0.20 * reg_factor
        assumptions.append(
            f"Lambda ({arch}, {int(mem_mb)} MB, {int(dur_ms)} ms avg) consumes {gb_seconds:,.0f} GB-s across {int(inv):,} invocations; AWS Always-Free 1M req + 400k GB-s deducted."
        )

        total_lambda = compute_usd + requests_usd
        if total_lambda > 18.0:
            t4g_small_est = 0.0168 * reg_factor * 730
            if total_lambda > t4g_small_est + 5:
                delta = round(total_lambda - t4g_small_est, 2)
                suggestions.append(
                    ArchitectureSuggestionOut(
                        suggestion_id=f"{comp.node_key}-lambda-to-ec2",
                        node_key=comp.node_key,
                        service_type="lambda",
                        title=f"Evaluate dedicated EC2/Fargate for high-volume {comp.label}",
                        current_config=f"Lambda {int(inv):,} req/mo @ {int(dur_ms)}ms / {int(mem_mb)}MB",
                        suggested_config="1x t4g.small (730 hrs/mo steady container/service)",
                        estimated_monthly_delta_usd=round(-delta, 2),
                        potential_savings_pct=round((delta / max(total_lambda, 0.01)) * 100.0, 1),
                        trade_offs="EC2 requires OS/scaling management whereas Lambda handles automatic per-request scaling.",
                        confidence="Medium",
                        assumptions=["Assumes steady sustained concurrency rather than extreme short spikes."],
                    )
                )

    elif comp.service_type == "ebs":
        vtype = str(cfg.get("volume_type") or "gp3")
        sgb = max(1.0, float(cfg.get("size_gb") or 50))
        cnt = max(1, int(cfg.get("count") or 1))
        iops = max(100.0, float(cfg.get("iops") or 3000))
        tp = max(125.0, float(cfg.get("throughput_mbps") or 125))

        gb_rate = BASE_EBS_GB_MONTH.get(vtype, 0.08) * reg_factor
        storage_usd = sgb * gb_rate * cnt
        if vtype == "gp3":
            extra_iops = max(0.0, iops - 3000.0) * 0.005 * cnt
            extra_tp = max(0.0, tp - 125.0) * 0.04 * cnt
            storage_usd += extra_iops + extra_tp
        elif vtype == "io2":
            storage_usd += iops * 0.065 * cnt
        assumptions.append(f"EBS {cnt}x {sgb:.0f} GB {vtype} estimated at ${gb_rate:.3f}/GB-mo in {region} (fallback catalog {FALLBACK_PRICING_UPDATED}).")

        if vtype == "gp2":
            gp3_save = round((BASE_EBS_GB_MONTH["gp2"] - BASE_EBS_GB_MONTH["gp3"]) * reg_factor * sgb * cnt, 2)
            suggestions.append(
                ArchitectureSuggestionOut(
                    suggestion_id=f"{comp.node_key}-gp2-to-gp3",
                    node_key=comp.node_key,
                    service_type="ebs",
                    title=f"Upgrade {comp.label} from gp2 to gp3",
                    current_config=f"{cnt}x {sgb:.0f} GB gp2",
                    suggested_config=f"{cnt}x {sgb:.0f} GB gp3",
                    estimated_monthly_delta_usd=round(-gp3_save, 2),
                    potential_savings_pct=20.0,
                    trade_offs="Live online conversion with higher baseline IOPS (3000).",
                    confidence="High",
                    assumptions=["Does not require more than 3000 IOPS or 125 MB/s throughput."],
                )
            )
        if sgb >= 250:
            suggestions.append(
                ArchitectureSuggestionOut(
                    suggestion_id=f"{comp.node_key}-ebs-rightsize",
                    node_key=comp.node_key,
                    service_type="ebs",
                    title=f"Review provisioned capacity on large volume {comp.label}",
                    current_config=f"{cnt}x {sgb:.0f} GB {vtype}",
                    suggested_config=f"{cnt}x {int(sgb * 0.6)} GB {vtype} (40% rightsize target)",
                    estimated_monthly_delta_usd=round(-storage_usd * 0.4, 2),
                    potential_savings_pct=40.0,
                    trade_offs="Shrinking EBS requires creating a smaller target volume and syncing filesystem data.",
                    confidence="Low",
                    assumptions=["Assumes <50% filesystem utilization based on typical over-allocation."],
                )
            )

    elif comp.service_type == "alb":
        cnt = max(1, int(cfg.get("count") or 1))
        hours = min(744.0, max(1.0, float(cfg.get("hours_per_month") or 730)))
        lcu = max(0.0, float(cfg.get("avg_lcu") or 1.0))
        hr_rate = 0.0225 * reg_factor
        lcu_rate = 0.008 * reg_factor
        compute_usd = cnt * hours * (hr_rate + lcu * lcu_rate)
        assumptions.append(f"ALB: {cnt}x {hours:.0f} hrs/mo @ ${hr_rate:.4f}/hr + {lcu:.1f} avg LCUs (${lcu_rate:.4f}/LCU-hr).")

    elif comp.service_type == "cloudfront":
        egress = max(0.0, float(cfg.get("data_transfer_out_gb") or 0))
        reqs_m = max(0.0, float(cfg.get("monthly_requests_millions") or 0))
        pclass = str(cfg.get("price_class") or "PriceClass_All")
        class_mult = 1.0 if pclass == "PriceClass_All" else (0.92 if pclass == "PriceClass_200" else 0.82)
        billable_gb = max(0.0, egress - 1000.0)  # CloudFront 1 TB always-free tier
        billable_req_m = max(0.0, reqs_m - 10.0)
        transfer_usd = billable_gb * 0.085 * class_mult
        requests_usd = billable_req_m * 1.00
        assumptions.append(
            f"CloudFront ({pclass}): {egress:.0f} GB egress & {reqs_m:.1f}M requests/mo after deducting 1 TB + 10M AWS Always-Free allowance."
        )

    monthly_total = round(compute_usd + storage_usd + requests_usd + transfer_usd, 2)
    annual_total = round(monthly_total * 12.0, 2)

    line = ComponentCostLineOut(
        node_key=comp.node_key,
        label=comp.label,
        service_type=comp.service_type,
        region=region,
        compute_usd=round(compute_usd, 2),
        storage_usd=round(storage_usd, 2),
        requests_usd=round(requests_usd, 2),
        data_transfer_usd=round(transfer_usd, 2),
        monthly_total_usd=monthly_total,
        annual_total_usd=annual_total,
        pricing_source=pricing_source,
        pricing_last_updated=last_updated,
        assumptions=assumptions,
    )
    return line, suggestions


def estimate_architecture(components: List[ArchComponentIn], project_id: Optional[int] = None) -> ArchitectureEstimateResponse:
    """Estimate total monthly/annual cost and optimization suggestions for a list of components."""
    breakdown: List[ComponentCostLineOut] = []
    all_suggestions: List[ArchitectureSuggestionOut] = []
    all_assumptions: List[str] = []
    sources_seen = set()

    for comp in components:
        line, sugs = _estimate_component(comp)
        breakdown.append(line)
        all_suggestions.extend(sugs)
        sources_seen.add(line.pricing_source)
        for a in line.assumptions:
            all_assumptions.append(f"[{comp.label}] {a}")

    total_monthly = round(sum(b.monthly_total_usd for b in breakdown), 2)
    total_annual = round(total_monthly * 12.0, 2)

    if not sources_seen:
        agg_source = "fallback_estimate"
        last_upd = FALLBACK_PRICING_UPDATED
    elif sources_seen == {"aws_pricing_api"}:
        agg_source = "aws_pricing_api"
        last_upd = utcnow().strftime("%Y-%m-%d")
    elif sources_seen == {"fallback_estimate"}:
        agg_source = "fallback_estimate"
        last_upd = FALLBACK_PRICING_UPDATED
    else:
        agg_source = "mixed"
        last_upd = utcnow().strftime("%Y-%m-%d")

    return ArchitectureEstimateResponse(
        project_id=project_id,
        total_estimated_monthly_usd=total_monthly,
        total_estimated_annual_usd=total_annual,
        pricing_source=agg_source,
        pricing_last_updated=last_upd,
        breakdown=breakdown,
        assumptions=all_assumptions,
        suggestions=sorted(all_suggestions, key=lambda s: s.estimated_monthly_delta_usd),
    )


def compare_configurations(req: ArchCompareConfigsRequest) -> ArchCompareConfigsResponse:
    base_est = estimate_architecture(req.baseline_components)
    cand_est = estimate_architecture(req.candidate_components)
    diff = round(cand_est.total_estimated_monthly_usd - base_est.total_estimated_monthly_usd, 2)
    pct = round((diff / base_est.total_estimated_monthly_usd) * 100.0, 1) if base_est.total_estimated_monthly_usd > 0 else 0.0
    return ArchCompareConfigsResponse(
        baseline_name=req.baseline_name,
        candidate_name=req.candidate_name,
        baseline_monthly_usd=base_est.total_estimated_monthly_usd,
        candidate_monthly_usd=cand_est.total_estimated_monthly_usd,
        monthly_difference_usd=diff,
        percentage_change=pct,
        baseline_estimate=base_est,
        candidate_estimate=cand_est,
    )


def _persist_estimate_snapshot(db: Session, user_id: int, project: ArchitectureProject, est: ArchitectureEstimateResponse) -> None:
    snap = ArchitectureCostEstimate(
        project_id=project.id,
        user_id=user_id,
        total_monthly_usd=est.total_estimated_monthly_usd,
        total_annual_usd=est.total_estimated_annual_usd,
        currency=est.currency,
        pricing_source=est.pricing_source,
        breakdown_json=json.dumps([b.model_dump() for b in est.breakdown]),
    )
    db.add(snap)
    db.flush()
    for b in est.breakdown:
        for text_item in b.assumptions:
            db.add(
                ArchitectureEstimateAssumption(
                    estimate_id=snap.id,
                    user_id=user_id,
                    component_node_key=b.node_key,
                    service_type=b.service_type,
                    assumption_text=text_item,
                    pricing_source=b.pricing_source,
                )
            )
    project.last_estimated_monthly_usd = est.total_estimated_monthly_usd


def _validate_user_connection(db: Session, user: User, aws_connection_id: Optional[int]) -> Optional[int]:
    if aws_connection_id is None:
        return None
    conn = db.query(AWSConnection).filter(AWSConnection.id == aws_connection_id).first()
    if conn is None or conn.user_id != user.id:
        raise ConnectionAccessDeniedError("Referenced AWS connection does not belong to your account.")
    return conn.id


def _project_to_detail(db: Session, project: ArchitectureProject) -> ArchProjectDetailOut:
    comps = [
        ArchComponentOut(
            id=c.id,
            node_key=c.node_key,
            service_type=c.service_type,  # type: ignore[arg-type]
            label=c.label,
            region=c.region,
            pos_x=c.pos_x,
            pos_y=c.pos_y,
            config=json.loads(c.config_json or "{}"),
        )
        for c in project.components
    ]
    conns = [
        ArchConnectionOut(
            id=e.id,
            source_node_key=e.source_node_key,
            target_node_key=e.target_node_key,
            relationship_label=e.relationship_label,
        )
        for e in project.connections
    ]
    est = estimate_architecture([ArchComponentIn(**c.model_dump(exclude={"id"})) for c in comps], project_id=project.id)
    return ArchProjectDetailOut(
        id=project.id,
        name=project.name,
        description=project.description,
        region=project.region,
        aws_connection_id=project.aws_connection_id,
        status=project.status,
        components=comps,
        connections=conns,
        latest_estimate=est,
        created_at=project.created_at.isoformat(),
        updated_at=project.updated_at.isoformat(),
    )


def list_projects(db: Session, user: User) -> List[ArchProjectSummaryOut]:
    rows = (
        db.query(ArchitectureProject)
        .filter(ArchitectureProject.user_id == user.id)
        .order_by(ArchitectureProject.updated_at.desc())
        .all()
    )
    return [
        ArchProjectSummaryOut(
            id=r.id,
            name=r.name,
            description=r.description,
            region=r.region,
            aws_connection_id=r.aws_connection_id,
            status=r.status,
            component_count=len(r.components),
            connection_count=len(r.connections),
            last_estimated_monthly_usd=r.last_estimated_monthly_usd,
            created_at=r.created_at.isoformat(),
            updated_at=r.updated_at.isoformat(),
        )
        for r in rows
    ]


def create_project(db: Session, user: User, body: ArchProjectCreate) -> ArchProjectDetailOut:
    conn_id = _validate_user_connection(db, user, body.aws_connection_id)
    project = ArchitectureProject(
        user_id=user.id,
        aws_connection_id=conn_id,
        name=body.name.strip(),
        description=body.description.strip(),
        region=body.region,
        status="linked" if conn_id else "draft",
    )
    db.add(project)
    db.flush()

    valid_keys = set()
    for c in body.components:
        valid_keys.add(c.node_key)
        db.add(
            ArchitectureComponent(
                project_id=project.id,
                user_id=user.id,
                node_key=c.node_key,
                service_type=c.service_type,
                label=c.label,
                region=c.region or body.region,
                pos_x=c.pos_x,
                pos_y=c.pos_y,
                config_json=json.dumps(c.config),
            )
        )
    for edge in body.connections:
        if edge.source_node_key in valid_keys and edge.target_node_key in valid_keys and edge.source_node_key != edge.target_node_key:
            db.add(
                ArchitectureConnection(
                    project_id=project.id,
                    user_id=user.id,
                    source_node_key=edge.source_node_key,
                    target_node_key=edge.target_node_key,
                    relationship_label=edge.relationship_label,
                )
            )
    db.flush()
    est = estimate_architecture(body.components, project_id=project.id)
    _persist_estimate_snapshot(db, user.id, project, est)
    db.commit()
    db.refresh(project)
    return _project_to_detail(db, project)


def get_project(db: Session, user: User, project_id: int) -> ArchProjectDetailOut:
    project = db.query(ArchitectureProject).filter(ArchitectureProject.id == project_id).first()
    if project is None:
        raise FileNotFoundError("Architecture project not found.")
    if project.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to access this architecture project.")
    return _project_to_detail(db, project)


def update_project(db: Session, user: User, project_id: int, body: ArchProjectUpdate) -> ArchProjectDetailOut:
    project = db.query(ArchitectureProject).filter(ArchitectureProject.id == project_id).first()
    if project is None:
        raise FileNotFoundError("Architecture project not found.")
    if project.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to modify this architecture project.")

    if body.name is not None:
        project.name = body.name.strip()
    if body.description is not None:
        project.description = body.description.strip()
    if body.region is not None:
        project.region = body.region
    if "aws_connection_id" in body.model_fields_set:
        conn_id = _validate_user_connection(db, user, body.aws_connection_id)
        project.aws_connection_id = conn_id
        project.status = "linked" if conn_id else "draft"

    if body.components is not None:
        db.query(ArchitectureComponent).filter(ArchitectureComponent.project_id == project.id).delete(synchronize_session=False)
        db.query(ArchitectureConnection).filter(ArchitectureConnection.project_id == project.id).delete(synchronize_session=False)
        valid_keys = set()
        for c in body.components:
            valid_keys.add(c.node_key)
            db.add(
                ArchitectureComponent(
                    project_id=project.id,
                    user_id=user.id,
                    node_key=c.node_key,
                    service_type=c.service_type,
                    label=c.label,
                    region=c.region or project.region,
                    pos_x=c.pos_x,
                    pos_y=c.pos_y,
                    config_json=json.dumps(c.config),
                )
            )
        if body.connections:
            seen_edges = set()
            for edge in body.connections:
                pair = (edge.source_node_key, edge.target_node_key)
                if (
                    edge.source_node_key in valid_keys
                    and edge.target_node_key in valid_keys
                    and edge.source_node_key != edge.target_node_key
                    and pair not in seen_edges
                ):
                    seen_edges.add(pair)
                    db.add(
                        ArchitectureConnection(
                            project_id=project.id,
                            user_id=user.id,
                            source_node_key=edge.source_node_key,
                            target_node_key=edge.target_node_key,
                            relationship_label=edge.relationship_label,
                        )
                    )
        est = estimate_architecture(body.components, project_id=project.id)
        _persist_estimate_snapshot(db, user.id, project, est)

    project.updated_at = utcnow()
    db.commit()
    db.refresh(project)
    return _project_to_detail(db, project)


def delete_project(db: Session, user: User, project_id: int) -> None:
    project = db.query(ArchitectureProject).filter(ArchitectureProject.id == project_id).first()
    if project is None:
        raise FileNotFoundError("Architecture project not found.")
    if project.user_id != user.id:
        raise ConnectionAccessDeniedError("You do not have permission to delete this architecture project.")
    db.delete(project)
    db.commit()


# Service-group mapping between Architecture Cost Twin components & AWS Cost Explorer SERVICE dimensions
SERVICE_GROUP_MAPPING = {
    "ec2": ("EC2 Compute", "Amazon Elastic Compute Cloud - Compute"),
    "ebs": ("EBS / EC2 Other", "EC2 - Other"),
    "s3": ("Amazon S3", "Amazon Simple Storage Service"),
    "rds": ("Amazon RDS", "Amazon Relational Database Service"),
    "lambda": ("AWS Lambda", "AWS Lambda"),
    "alb": ("Elastic Load Balancing", "Elastic Load Balancing"),
    "cloudfront": ("Amazon CloudFront", "Amazon CloudFront"),
}


def compare_planned_vs_actual(
    db: Session,
    user: User,
    project_id: int,
    req: PlannedVsActualRequest,
) -> PlannedVsActualResponse:
    """Compare a saved Architecture Cost Twin plan against Cost Explorer service-level actuals & forecast."""
    detail = get_project(db, user, project_id)
    est = detail.latest_estimate or estimate_architecture([], project_id=project_id)
    planned_total = est.total_estimated_monthly_usd

    today = date.today()
    s_date = req.billing_period_start or today.replace(day=1).isoformat()
    e_date = req.billing_period_end or (today + timedelta(days=1)).isoformat()

    # Aggregate planned spend by service_type
    planned_by_type: Dict[str, float] = {}
    for line in est.breakdown:
        planned_by_type[line.service_type] = planned_by_type.get(line.service_type, 0.0) + line.monthly_total_usd

    # Demo mode strictly isolated from real AWS accounts
    if req.demo:
        demo_cost = demo_service.get_demo_costs()
        ce_by_service = {s["service"]: float(s["amount"]) for s in demo_cost.get("by_service", [])}
        actual_total = round(sum(ce_by_service.values()), 2)
        days_elapsed = max(today.day, 1)
        days_in_month = 30
        forecast_total = round((actual_total / days_elapsed) * days_in_month, 2)
        rows = _build_comparison_rows(planned_by_type, ce_by_service)
        diff = round(actual_total - planned_total, 2)
        dev_pct = round((diff / planned_total) * 100.0, 1) if planned_total > 0 else None
        explanation = (
            f"DEMO DATA: Planned architecture totals ${planned_total:.2f}/mo vs demo actual spend ${actual_total:.2f} "
            f"(forecast ${forecast_total:.2f}/mo). Top demo variance comes from {rows[0].service_group if rows else 'EC2'}."
        )
        return PlannedVsActualResponse(
            project_id=project_id,
            project_name=detail.name,
            status="ok",
            data_origin="demo",
            billing_period_start=s_date,
            billing_period_end=e_date,
            planned_monthly_usd=planned_total,
            actual_billed_usd=actual_total,
            forecast_monthly_usd=forecast_total,
            difference_usd=diff,
            deviation_pct=dev_pct,
            service_comparisons=rows,
            explanation=explanation,
            retrieved_at=utcnow_iso(),
        )

    target_conn_id = req.connection_id or detail.aws_connection_id
    cost_resp = get_cost_analysis(
        db=db,
        user=user,
        granularity="MONTHLY",
        start_date=s_date,
        end_date=e_date,
        connection_id=target_conn_id,
        force_refresh=False,
    )
    if cost_resp.data_origin == "unavailable":
        return PlannedVsActualResponse(
            project_id=project_id,
            project_name=detail.name,
            status=cost_resp.status,
            data_origin="unavailable",
            billing_period_start=s_date,
            billing_period_end=e_date,
            planned_monthly_usd=planned_total,
            actual_billed_usd=None,
            forecast_monthly_usd=None,
            difference_usd=None,
            deviation_pct=None,
            service_comparisons=_build_comparison_rows(planned_by_type, {}),
            explanation=cost_resp.message,
            retrieved_at=utcnow_iso(),
        )

    ce_by_service = {s.service: float(s.amount) for s in cost_resp.by_service}
    actual_total = round(sum(ce_by_service.values()), 4)

    # Attempt Cost Explorer forecast (when permission ce:GetCostForecast exists & month isn't in the past)
    forecast_total: Optional[float] = None
    try:
        ctx = get_customer_context(db, user, connection_id=target_conn_id)
        month_end = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        if today < month_end:
            ce = ctx.client("ce", region_override="us-east-1")
            f_resp = ce.get_cost_forecast(
                TimePeriod={"Start": today.isoformat(), "End": month_end.isoformat()},
                Metric="UNBLENDED_COST",
                Granularity="MONTHLY",
            )
            val = f_resp.get("Total", {}).get("Amount")
            if val is not None:
                forecast_total = round(float(val), 2)
    except Exception as exc:
        logger.debug("Cost Explorer forecast unavailable for user=%s: %s", user.id, exc)

    rows = _build_comparison_rows(planned_by_type, ce_by_service)
    diff = round(actual_total - planned_total, 2)
    dev_pct = round((diff / planned_total) * 100.0, 1) if planned_total > 0 else None

    # Generate evidence-backed explanation
    explanation = _explain_variance(planned_total, actual_total, forecast_total, rows, s_date, e_date)

    db.add(
        ArchitectureActualComparison(
            project_id=project_id,
            user_id=user.id,
            aws_connection_id=target_conn_id,
            billing_period_start=s_date,
            billing_period_end=e_date,
            planned_monthly_usd=planned_total,
            actual_spend_usd=actual_total,
            forecast_spend_usd=forecast_total,
            difference_usd=diff,
            deviation_pct=dev_pct,
            comparison_json=json.dumps([r.model_dump() for r in rows]),
            explanation=explanation,
        )
    )
    db.commit()

    return PlannedVsActualResponse(
        project_id=project_id,
        project_name=detail.name,
        status=cost_resp.status,
        data_origin=cost_resp.data_origin,
        billing_period_start=s_date,
        billing_period_end=e_date,
        currency=cost_resp.currency,
        planned_monthly_usd=planned_total,
        actual_billed_usd=actual_total,
        forecast_monthly_usd=forecast_total,
        difference_usd=diff,
        deviation_pct=dev_pct,
        service_comparisons=rows,
        explanation=explanation,
        retrieved_at=utcnow_iso(),
    )


def _build_comparison_rows(planned_by_type: Dict[str, float], ce_by_service: Dict[str, float]) -> List[ServiceComparisonRowOut]:
    rows: List[ServiceComparisonRowOut] = []
    matched_ce = set()
    for stype, planned_amt in planned_by_type.items():
        group_name, ce_name = SERVICE_GROUP_MAPPING.get(stype, (stype.upper(), stype))
        actual_amt = ce_by_service.get(ce_name, 0.0) if ce_by_service else None
        if ce_name in ce_by_service:
            matched_ce.add(ce_name)
        diff = round(actual_amt - planned_amt, 2) if actual_amt is not None else None
        dev = round((diff / planned_amt) * 100.0, 1) if (diff is not None and planned_amt > 0) else None
        rows.append(
            ServiceComparisonRowOut(
                service_group=group_name,
                aws_cost_explorer_service=ce_name,
                planned_monthly_usd=round(planned_amt, 2),
                actual_billed_usd=round(actual_amt, 4) if actual_amt is not None else None,
                difference_usd=diff,
                deviation_pct=dev,
                note="Service-level Cost Explorer match" if actual_amt is not None else "Actuals unavailable",
            )
        )
    # Include unmapped AWS Cost Explorer services so user sees full account spend vs plan
    for ce_name, amt in sorted(ce_by_service.items(), key=lambda x: x[1], reverse=True):
        if ce_name not in matched_ce and amt > 0:
            rows.append(
                ServiceComparisonRowOut(
                    service_group="Unplanned AWS Service",
                    aws_cost_explorer_service=ce_name,
                    planned_monthly_usd=0.0,
                    actual_billed_usd=round(amt, 4),
                    difference_usd=round(amt, 2),
                    deviation_pct=None,
                    note="Present in Cost Explorer billing but not included in this architecture plan.",
                )
            )
    return rows


def _explain_variance(
    planned: float,
    actual: float,
    forecast: Optional[float],
    rows: List[ServiceComparisonRowOut],
    s_date: str,
    e_date: str,
) -> str:
    overruns = [r for r in rows if (r.difference_usd or 0) > 0]
    unplanned = [r for r in rows if r.planned_monthly_usd == 0 and (r.actual_billed_usd or 0) > 0]
    parts = [
        f"For {s_date} to {e_date}, your Cost Explorer service-level actual spend is ${actual:.2f} vs planned monthly estimate ${planned:.2f}."
    ]
    if forecast is not None:
        parts.append(f"AWS Cost Explorer end-of-month forecast is ${forecast:.2f}.")
    if overruns:
        top_over = max(overruns, key=lambda r: r.difference_usd or 0)
        parts.append(
            f"Largest positive variance is {top_over.aws_cost_explorer_service} (+${top_over.difference_usd:.2f})."
        )
    if unplanned:
        names = ", ".join(r.aws_cost_explorer_service for r in unplanned[:3])
        parts.append(f"Unplanned billed services detected in this account: {names}.")
    if actual <= planned and not overruns:
        parts.append("Actual spending to date remains within the planned monthly estimate (note: partial-month periods reflect MTD rather than a full 30-day cycle).")
    return " ".join(parts)
