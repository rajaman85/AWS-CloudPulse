"""What-if Cost Simulator using AWS Price List API where accessible + labeled reference approximations."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.simulator import SimulationRequest, SimulationResponse, SimulatorCatalogResponse
from app.services.aws_client import get_platform_client


logger = logging.getLogger("cloudpulse.simulator")

REGION_NAME_MAP = {
    "ap-south-1": "Asia Pacific (Mumbai)",
    "us-east-1": "US East (N. Virginia)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "EU (Ireland)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
}

# Reference ap-south-1 on-demand USD rates used ONLY when live AWS Pricing API is unavailable
REF_EC2_HOURLY_USD = {
    "t4g.micro": 0.0056,
    "t4g.small": 0.0112,
    "t3.micro": 0.0112,
    "t3.small": 0.0224,
    "t3.medium": 0.0448,
    "t3.large": 0.0896,
    "t2.micro": 0.0124,
    "t2.small": 0.0248,
    "c7i-flex.large": 0.08479,
    "m7i-flex.large": 0.10075,
}

REF_EBS_GB_MONTHLY_USD = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io2": 0.125,
    "st1": 0.045,
    "sc1": 0.015,
}

REF_RDS_HOURLY_USD = {
    "db.t4g.micro": 0.018,
    "db.t3.micro": 0.019,
    "db.t3.small": 0.038,
    "db.t3.medium": 0.076,
    "db.m6i.large": 0.192,
}

REF_S3_GB_MONTHLY_USD = {
    "STANDARD": 0.025,
    "STANDARD_IA": 0.0138,
    "INTELLIGENT_TIERING": 0.025,
    "GLACIER_IR": 0.005,
}


def get_simulator_catalog() -> SimulatorCatalogResponse:
    return SimulatorCatalogResponse(
        regions=list(REGION_NAME_MAP.keys()),
        ec2_instance_types=list(REF_EC2_HOURLY_USD.keys()),
        ebs_volume_types=list(REF_EBS_GB_MONTHLY_USD.keys()),
        rds_instance_classes=list(REF_RDS_HOURLY_USD.keys()),
        s3_storage_classes=list(REF_S3_GB_MONTHLY_USD.keys()),
    )


def _lookup_ec2_price_from_aws(instance_type: str, region: str) -> Optional[float]:
    """Attempt live lookup via AWS Price List Query API (us-east-1 endpoint)."""
    location = REGION_NAME_MAP.get(region)
    if not location:
        return None
    try:
        pricing = get_platform_client("pricing", region="us-east-1")
        resp = pricing.get_products(
            ServiceCode="AmazonEC2",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": "Linux"},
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
                    if usd is not None:
                        val = float(usd)
                        if val > 0:
                            return val
    except Exception as exc:
        logger.debug("AWS Pricing API fallback for %s in %s: %s", instance_type, region, exc)
    return None


def _estimate_ec2(
    instance_type: str,
    count: int,
    hours: float,
    storage_gb: float,
    storage_type: str,
    region: str,
) -> Tuple[float, str, List[str]]:
    live_rate = _lookup_ec2_price_from_aws(instance_type, region)
    if live_rate is not None:
        source = "aws_pricing_api"
        hourly = live_rate
        note = f"EC2 rate ${hourly:.4f}/hr fetched from AWS Price List API for Linux On-Demand in {region}."
    else:
        source = "approximated_reference"
        hourly = REF_EC2_HOURLY_USD.get(instance_type, 0.0224)
        note = f"EC2 rate ${hourly:.4f}/hr uses reference on-demand approximation for {region} (AWS Pricing API unavailable)."
    ebs_rate = REF_EBS_GB_MONTHLY_USD.get(storage_type, 0.08)
    total = (hourly * hours * count) + (ebs_rate * storage_gb * count)
    assumptions = [
        note,
        f"Attached EBS assumed at {storage_gb} GiB {storage_type} (${ebs_rate}/GB-month) per instance.",
        "Excludes data transfer, Free Tier credits, and Savings Plans/Reserved Instances.",
    ]
    return round(total, 2), source, assumptions


def run_simulation(req: SimulationRequest) -> SimulationResponse:
    """Compute current vs proposed simulated monthly costs with explicit source & assumptions."""
    assumptions: List[str] = []
    pricing_source = "approximated_reference"

    if req.service == "ec2":
        cur_cost, src1, a1 = _estimate_ec2(
            req.current_instance_type or "t3.small",
            req.current_count,
            req.current_hours_per_month,
            req.current_storage_gb,
            req.current_storage_type or "gp3",
            req.region,
        )
        prop_cost, src2, a2 = _estimate_ec2(
            req.proposed_instance_type or "t3.micro",
            req.proposed_count,
            req.proposed_hours_per_month,
            req.proposed_storage_gb,
            req.proposed_storage_type or "gp3",
            req.region,
        )
        pricing_source = "aws_pricing_api" if (src1 == "aws_pricing_api" and src2 == "aws_pricing_api") else "approximated_reference"
        assumptions = list(dict.fromkeys(a1 + a2))

    elif req.service == "ebs":
        cur_rate = REF_EBS_GB_MONTHLY_USD.get(req.current_storage_type or "gp2", 0.10)
        prop_rate = REF_EBS_GB_MONTHLY_USD.get(req.proposed_storage_type or "gp3", 0.08)
        cur_cost = round(cur_rate * req.current_storage_gb * req.current_count, 2)
        prop_cost = round(prop_rate * req.proposed_storage_gb * req.proposed_count, 2)
        assumptions = [
            f"Current: {req.current_count} x {req.current_storage_gb} GiB {req.current_storage_type} @ ${cur_rate}/GB-month (reference rate).",
            f"Proposed: {req.proposed_count} x {req.proposed_storage_gb} GiB {req.proposed_storage_type} @ ${prop_rate}/GB-month (reference rate).",
            "Excludes provisioned IOPS/throughput above baseline and EBS snapshot storage.",
        ]

    elif req.service == "rds":
        cur_hr = REF_RDS_HOURLY_USD.get(req.current_instance_type or "db.t3.small", 0.038)
        prop_hr = REF_RDS_HOURLY_USD.get(req.proposed_instance_type or "db.t3.micro", 0.019)
        ebs_rate = 0.115  # RDS gp2/gp3 reference rate in ap-south-1
        cur_cost = round((cur_hr * req.current_hours_per_month + ebs_rate * req.current_storage_gb) * req.current_count, 2)
        prop_cost = round((prop_hr * req.proposed_hours_per_month + ebs_rate * req.proposed_storage_gb) * req.proposed_count, 2)
        assumptions = [
            f"Reference Single-AZ RDS MySQL/PostgreSQL rates in {req.region}: current ${cur_hr}/hr vs proposed ${prop_hr}/hr.",
            f"RDS storage approximated at ${ebs_rate}/GB-month.",
            "Multi-AZ doubles compute and storage charges; Free Tier 750h not deducted.",
        ]

    elif req.service == "s3":
        cur_rate = REF_S3_GB_MONTHLY_USD.get(req.current_storage_type or "STANDARD", 0.025)
        prop_rate = REF_S3_GB_MONTHLY_USD.get(req.proposed_storage_type or "STANDARD_IA", 0.0138)
        cur_cost = round(cur_rate * req.current_storage_gb, 2)
        prop_cost = round(prop_rate * req.proposed_storage_gb, 2)
        assumptions = [
            f"Reference S3 storage rates in {req.region}: {req.current_storage_type} (${cur_rate}/GB-mo) vs {req.proposed_storage_type} (${prop_rate}/GB-mo).",
            "Excludes PUT/GET request charges, retrieval fees (for IA/Glacier), and data transfer out.",
        ]

    else:  # lambda
        # AWS Lambda: $0.20 per 1M requests + $0.0000166667 per GB-second
        req_cost = (req.monthly_requests / 1_000_000.0) * 0.20
        dur_sec = req.avg_duration_ms / 1000.0
        cur_gb_sec = req.monthly_requests * dur_sec * (req.current_memory_mb / 1024.0)
        prop_gb_sec = req.monthly_requests * dur_sec * (req.proposed_memory_mb / 1024.0)
        cur_cost = round(req_cost + cur_gb_sec * 0.0000166667, 2)
        prop_cost = round(req_cost + prop_gb_sec * 0.0000166667, 2)
        assumptions = [
            "Calculated using standard x86 Lambda pricing ($0.20/1M requests + $0.0000166667/GB-second) before 1M requests / 400k GB-s Free Tier.",
            "Assumes identical execution duration across memory changes; higher memory may actually reduce duration.",
        ]

    diff = round(cur_cost - prop_cost, 2)
    pct = round((diff / cur_cost) * 100.0, 2) if cur_cost > 0 else 0.0

    return SimulationResponse(
        service=req.service,
        region=req.region,
        pricing_source=pricing_source,
        current_estimated_monthly_usd=cur_cost,
        proposed_estimated_monthly_usd=prop_cost,
        monthly_difference_usd=diff,
        estimated_savings_pct=pct,
        assumptions=assumptions,
        breakdown={
            "current_count": req.current_count,
            "proposed_count": req.proposed_count,
            "current_hours_per_month": req.current_hours_per_month,
            "proposed_hours_per_month": req.proposed_hours_per_month,
        },
    )
