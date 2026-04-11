"""Cloud pricing local skill adapter for high-level multi-cloud cost estimation."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


PROVIDERS = {
    "aws": ["aws", "ec2", "rds", "s3", "lambda"],
    "azure": ["azure", "vm", "functions", "cosmos", "blob"],
    "gcp": ["gcp", "google", "compute engine", "cloud sql", "cloud storage"],
}


def _pick_providers(message: str) -> List[str]:
    lowered = (message or "").lower()
    picked: List[str] = []
    for provider, tokens in PROVIDERS.items():
        if any(token in lowered for token in tokens):
            picked.append(provider)

    if not picked:
        return ["aws", "azure", "gcp"]
    return picked


def _extract_quantity(message: str, pattern: str) -> Optional[str]:
    match = re.search(pattern, message, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(1)


def _workload_summary(message: str) -> str:
    compute = _extract_quantity(message, r"(\d+)\s*(?:vm|instance|server)s?")
    storage = _extract_quantity(message, r"(\d+)\s*(?:gb|tb)\s*(?:storage|disk|ssd|hdd)?")
    traffic = _extract_quantity(message, r"(\d+)\s*(?:gb|tb)\s*(?:egress|traffic|transfer)")

    parts: List[str] = []
    if compute:
        parts.append(f"compute nodes: {compute}")
    if storage:
        parts.append(f"storage volume hint: {storage}")
    if traffic:
        parts.append(f"egress/traffic hint: {traffic}")

    if not parts:
        return "No structured sizing numbers detected in your prompt."
    return "; ".join(parts)


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    providers = _pick_providers(message or "")
    provider_text = ", ".join(provider.upper() for provider in providers)
    summary = _workload_summary(message or "")

    response = (
        "[cloud-pricing] Multi-cloud estimate scaffold\n"
        f"- Providers in scope: {provider_text}\n"
        f"- Parsed workload hints: {summary}\n"
        "- Cost buckets to fill: compute, storage, database, egress/network, managed services\n"
        "- Pricing strategy: compare on-demand baseline, then reserved/commitment discounts\n"
        "- Next input needed: region, runtime profile (24x7 vs burst), HA requirements, monthly traffic\n"
        "- Tip: ask follow-up like 'compare aws vs azure for 4 vm 2tb storage 5tb egress in singapore'"
    )

    return {
        "response": response,
        "project_id": project_id,
        "user_id": user_id,
    }
