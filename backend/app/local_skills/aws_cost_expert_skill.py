"""AWS cost expert local skill — estimation and optimization guidance.

Routes cost estimation questions to the LLM proxy for accurate, up-to-date
pricing, with a rule-based fallback for common EC2/RDS scenarios.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib import request as urllib_request


SKILL_DESCRIPTION = (
    "AWS cost estimation and optimization: estimates EC2, RDS, Lambda, S3, and "
    "other AWS service costs; provides savings recommendations and right-sizing advice."
)

SKILL_ALIASES = ["aws-cost-expert", "aws-cost", "aws"]

TOPIC_HINTS = {
    "ec2": ["ec2", "instance", "compute", "server", "graviton", "ri", "reserved"],
    "lambda": ["lambda", "function", "invocation", "gb-second", "serverless"],
    "storage": ["s3", "storage", "bucket", "glacier", "ia"],
    "database": ["rds", "aurora", "dynamodb", "database"],
    "network": ["egress", "nat", "transfer", "cloudfront", "cdn"],
}

# Fallback rates used only when LLM is unavailable
EC2_HOURLY_USD: Dict[str, float] = {
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "m5.large": 0.0960,
    "c5.large": 0.0850,
    "r5.large": 0.1260,
}

RDS_HOURLY_USD: Dict[str, float] = {
    "mysql": 0.0680,
    "postgres": 0.0680,
}


def _is_estimation_request(message: str) -> bool:
    lowered = (message or "").lower()
    markers = ["estimate", "estimation", "cost", "price", "how much", "quote", "budget", "spend"]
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
    if "postgres" in lowered or "postgresql" in lowered:
        return "postgres"
    return "mysql"


def _format_usd(value: float) -> str:
    return f"${value:,.2f}"


def _rule_based_estimation(message: str) -> str:
    """Fallback estimation using hardcoded rates when LLM is unavailable."""
    lowered = (message or "").lower()
    monthly_hours = 730

    ec2_count = _extract_ec2_count(lowered) if any(k in lowered for k in ("ec2", "instance", "vm", "server", "compute")) else 0
    ec2_type = _extract_instance_type(lowered)
    ec2_hourly = EC2_HOURLY_USD[ec2_type]
    ec2_cost = ec2_count * ec2_hourly * monthly_hours

    rds_count = _extract_rds_count(lowered)
    rds_engine = _extract_rds_engine(lowered)
    rds_hourly = RDS_HOURLY_USD[rds_engine]
    rds_cost = rds_count * rds_hourly * monthly_hours

    total = ec2_cost + rds_cost
    total_commit = total * 0.62

    lines: List[str] = ["[aws-cost-expert] AWS cost estimation (rule-based fallback — rates may be outdated)"]
    if ec2_count > 0:
        lines.append(f"- EC2: {ec2_count} x {ec2_type} → {_format_usd(ec2_cost)}/month")
    if rds_count > 0:
        lines.append(f"- RDS ({rds_engine}): {rds_count} x db.t3.medium-equivalent → {_format_usd(rds_cost)}/month")
    if total > 0:
        lines.append(f"- Total On-Demand: {_format_usd(total)}/month")
        lines.append(f"- Approx 1yr commitment blend (~38% off): {_format_usd(total_commit)}/month")
    else:
        lines.append("- No compute/database quantities detected — please specify service, count, and region.")

    lines.extend([
        "- Assumptions: us-east-1, 24x7 runtime",
        "- Excludes: storage, IOPS, data transfer, support, taxes",
        "- Note: use /skill aws-cost-expert with specific details for a more accurate estimate",
    ])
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


def _invoke_llm(message: str) -> Optional[str]:
    """Call the OpenAI-compatible proxy for a live LLM estimation."""
    try:
        # Import settings lazily to avoid circular imports
        from app.core.config import settings
        from app.core.chat_runtime_config import get_chat_runtime_settings

        runtime = get_chat_runtime_settings()
        base_url = str(runtime.get("OLLAMA_BASE_URL", settings.OLLAMA_BASE_URL)).rstrip("/")
        model_name = str(runtime.get("OLLAMA_MODEL", settings.OLLAMA_MODEL))
        temperature = float(runtime.get("CHAT_AGENT_LLM_TEMPERATURE", settings.CHAT_AGENT_LLM_TEMPERATURE))
        max_tokens = int(runtime.get("CHAT_AGENT_LLM_MAX_TOKENS", settings.CHAT_AGENT_LLM_MAX_TOKENS))

        endpoint = f"{base_url}/v1/chat/completions"
        prompt = (
            "You are an AWS cost expert with up-to-date knowledge of AWS pricing.\n"
            "Provide a structured cost estimation for the user's request.\n"
            "Rules:\n"
            "1) Give specific dollar ranges based on current AWS pricing (include the region assumption).\n"
            "2) Break down by service (EC2, RDS, S3, data transfer, etc.).\n"
            "3) Provide On-Demand vs Reserved/Savings Plan comparison.\n"
            "4) List all assumptions clearly.\n"
            "5) Mention what additional info would improve the estimate.\n"
            "6) Keep answer concise and structured.\n"
            f"User request: {message}"
        )

        payload: Dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        req = urllib_request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib_request.urlopen(req, timeout=120) as resp:
            body = resp.read().decode("utf-8")

        parsed = json.loads(body)
        choices = parsed.get("choices") if isinstance(parsed, dict) else None
        if choices and isinstance(choices, list):
            content = (choices[0].get("message") or {}).get("content") or ""
            text = str(content).strip()
            if text:
                return text
        return None
    except Exception:
        return None


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    lowered = (message or "").lower()

    if _is_estimation_request(lowered):
        # Try LLM-powered estimation first
        llm_response = _invoke_llm(message)
        if llm_response:
            return {
                "response": f"[aws-cost-expert]\n\n{llm_response}",
                "project_id": project_id,
                "user_id": user_id,
                "confidence": "medium",
                "estimation_source": "llm",
            }

        # Fallback to rule-based estimation
        return {
            "response": _rule_based_estimation(lowered),
            "project_id": project_id,
            "user_id": user_id,
            "confidence": "low",
            "estimation_source": "rule_based_fallback",
        }

    # Non-estimation: cost optimization playbook
    topics = _detect_topics(message or "")

    lines: List[str] = ["[aws-cost-expert] Cost optimization playbook"]
    for topic in topics:
        actions = _topic_actions(topic)
        lines.append(f"- {topic.upper()} focus:")
        for action in actions:
            lines.append(f"  • {action}")

    lines.extend([
        "- Metrics needed for quantified savings: current monthly cost by service, utilization %, and commitment coverage",
        "- Next command: ask 'estimate cost for <service/workload>' for a pricing breakdown",
    ])

    return {
        "response": "\n".join(lines),
        "project_id": project_id,
        "user_id": user_id,
    }
