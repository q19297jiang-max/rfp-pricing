"""AWS cost optimization local skill adapter."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


TOPIC_HINTS = {
    "ec2": ["ec2", "instance", "compute", "server", "graviton", "ri", "reserved"],
    "lambda": ["lambda", "function", "invocation", "gb-second", "serverless"],
    "storage": ["s3", "storage", "bucket", "glacier", "ia"],
    "database": ["rds", "aurora", "dynamodb", "database"],
    "network": ["egress", "nat", "transfer", "cloudfront", "cdn"],
}

EC2_HOURLY_USD = {
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "m5.large": 0.0960,
    "c5.large": 0.0850,
    "r5.large": 0.1260,
}

RDS_HOURLY_USD = {
    "mysql": 0.0680,      # approx db.t3.medium us-east-1
    "postgres": 0.0680,   # approx db.t3.medium us-east-1
}


def _is_estimation_request(message: str) -> bool:
    lowered = (message or "").lower()
    markers = ["estimate", "estimation", "cost", "price", "how much", "quote"]
    return any(marker in lowered for marker in markers)


def _extract_ec2_count(message: str) -> int:
    lowered = (message or "").lower()
    specific = re.search(r"(\d+)\s*[*x×]?\s*(?:ec2|instance|instances|vm|vms)", lowered)
    if specific:
        return max(1, int(specific.group(1)))

    generic = re.search(r"\b(\d+)\b", lowered)
    if generic:
        return max(1, int(generic.group(1)))
    return 1


def _extract_instance_type(message: str) -> str:
    lowered = (message or "").lower()
    for instance_type in EC2_HOURLY_USD:
        if instance_type in lowered:
            return instance_type
    return "t3.medium"


def _extract_rds_count(message: str) -> int:
    lowered = (message or "").lower()
    specific = re.search(r"(\d+)\s*[*x×]?\s*(?:rds|database|db)\b", lowered)
    if specific:
        return max(1, int(specific.group(1)))
    return 0


def _extract_rds_engine(message: str) -> str:
    lowered = (message or "").lower()
    if "mysql" in lowered:
        return "mysql"
    if "postgres" in lowered or "postgresql" in lowered:
        return "postgres"
    return "mysql"


def _format_usd(value: float) -> str:
    return f"${value:,.2f}"


def _ec2_estimation_response(message: str) -> str:
    count = _extract_ec2_count(message)
    instance_type = _extract_instance_type(message)
    hourly = EC2_HOURLY_USD[instance_type]
    monthly_hours = 730

    on_demand_monthly = count * hourly * monthly_hours
    reserved_1y_monthly = on_demand_monthly * 0.62
    spot_monthly = on_demand_monthly * 0.35

    return (
        "[aws-cost-expert] EC2 cost estimation (rough)\n"
        f"- Input: {count} x {instance_type} (assumed us-east-1, 24x7 runtime)\n"
        f"- On-Demand: {_format_usd(on_demand_monthly)}/month\n"
        f"- 1yr Savings Plan / RI (~38% off): {_format_usd(reserved_1y_monthly)}/month\n"
        f"- Spot (~65% off, interruptible): {_format_usd(spot_monthly)}/month\n"
        "- Excludes: EBS, data transfer, load balancer, support, taxes\n"
        "- Refine with: region, exact instance type, uptime profile, storage size"
    )


def _multi_service_estimation_response(message: str) -> str:
    lowered = (message or "").lower()
    monthly_hours = 730

    ec2_count = _extract_ec2_count(lowered) if "ec2" in lowered or "instance" in lowered or "vm" in lowered else 0
    ec2_type = _extract_instance_type(lowered)
    ec2_hourly = EC2_HOURLY_USD[ec2_type]
    ec2_on_demand = ec2_count * ec2_hourly * monthly_hours

    rds_count = _extract_rds_count(lowered)
    rds_engine = _extract_rds_engine(lowered)
    rds_hourly = RDS_HOURLY_USD[rds_engine]
    rds_on_demand = rds_count * rds_hourly * monthly_hours

    total_on_demand = ec2_on_demand + rds_on_demand
    total_commit_1y = total_on_demand * 0.62

    lines: List[str] = ["[aws-cost-expert] AWS cost estimation (rough)"]
    if ec2_count > 0:
        lines.append(f"- EC2: {ec2_count} x {ec2_type} → {_format_usd(ec2_on_demand)}/month")
    if rds_count > 0:
        lines.append(f"- RDS ({rds_engine}): {rds_count} x db.t3.medium-equivalent → {_format_usd(rds_on_demand)}/month")

    lines.extend(
        [
            f"- Total On-Demand: {_format_usd(total_on_demand)}/month",
            f"- Approx 1yr commitment blend (~38% off): {_format_usd(total_commit_1y)}/month",
            "- Assumptions: us-east-1, 24x7 runtime, instance-only pricing",
            "- Excludes: storage (EBS/RDS GB-month), IOPS, backup, data transfer, support, taxes",
        ]
    )

    return "\n".join(lines)


def _detect_topics(message: str) -> List[str]:
    lowered = (message or "").lower()
    topics: List[str] = []
    for topic, hints in TOPIC_HINTS.items():
        if any(hint in lowered for hint in hints):
            topics.append(topic)

    if not topics:
        return ["ec2", "lambda", "storage", "database", "network"]
    return topics


def _topic_actions(topic: str) -> List[str]:
    if topic == "ec2":
        return [
            "Right-size underutilized instances and remove idle resources",
            "Use Savings Plans / Reserved Instances for steady baseline",
            "Move suitable workloads to Spot or Graviton for better $/performance",
        ]
    if topic == "lambda":
        return [
            "Run memory-power tuning to minimize GB-second cost",
            "Reduce invocation count via batching and async flows",
            "Review provisioned concurrency only for latency-critical paths",
        ]
    if topic == "storage":
        return [
            "Apply S3 lifecycle to IA/Glacier tiers by access pattern",
            "Enable Intelligent-Tiering for unpredictable datasets",
            "Delete stale versions, incomplete multipart uploads, and orphaned objects",
        ]
    if topic == "database":
        return [
            "Right-size RDS/Aurora instances and storage class",
            "Use reserved capacity where utilization is stable",
            "Review backup retention and replica footprint",
        ]
    return [
        "Reduce NAT/data transfer by using VPC endpoints where possible",
        "Optimize egress via CDN caching and origin shielding",
        "Audit cross-region traffic and unnecessary inter-AZ chatter",
    ]


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    lowered = (message or "").lower()

    if _is_estimation_request(lowered):
        topics = _detect_topics(lowered)
        if "ec2" in topics or "database" in topics:
            return {
                "response": _multi_service_estimation_response(lowered),
                "project_id": project_id,
                "user_id": user_id,
            }

        return {
            "response": (
                "[aws-cost-expert] I can estimate AWS costs, but I need workload specifics. "
                "Please provide service, quantity, region, and usage profile (e.g. 'estimate 2 x t3.medium EC2 in us-east-1 24x7')."
            ),
            "project_id": project_id,
            "user_id": user_id,
        }

    topics = _detect_topics(message or "")

    lines: List[str] = ["[aws-cost-expert] Cost optimization playbook"]
    for topic in topics:
        actions = _topic_actions(topic)
        lines.append(f"- {topic.upper()} focus:")
        for action in actions:
            lines.append(f"  • {action}")

    lines.extend(
        [
            "- Metrics needed for quantified savings: current monthly cost by service, utilization %, and commitment coverage",
            "- Next command: ask 'build a 30-day aws cost optimization plan for <service/workload>'",
        ]
    )

    return {
        "response": "\n".join(lines),
        "project_id": project_id,
        "user_id": user_id,
    }
