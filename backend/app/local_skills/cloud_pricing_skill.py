"""Cloud pricing local skill — multi-cloud cost estimation powered by LLM.

Supports AWS, Azure, GCP cost estimation using the OpenAI-compatible proxy,
with structured workload parsing and rule-based fallback.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib import request as urllib_request


SKILL_DESCRIPTION = (
    "Multi-cloud cost estimation: compares AWS, Azure, and GCP pricing for compute, "
    "storage, database, and networking workloads. Use for cloud migration cost analysis "
    "or multi-cloud architecture pricing."
)

SKILL_ALIASES = ["cloud-pricing", "cloud-cost", "multi-cloud"]

PROVIDERS = {
    "aws": ["aws", "ec2", "rds", "s3", "lambda", "amazon"],
    "azure": ["azure", "microsoft", "azure vm", "functions", "cosmos", "blob"],
    "gcp": ["gcp", "google", "gce", "compute engine", "cloud sql", "cloud storage", "bigquery"],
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
    return match.group(1) if match else None


def _workload_summary(message: str) -> str:
    compute = _extract_quantity(message, r"(\d+)\s*(?:vm|instance|server)s?")
    storage = _extract_quantity(message, r"(\d+)\s*(?:gb|tb)\s*(?:storage|disk|ssd|hdd)?")
    traffic = _extract_quantity(message, r"(\d+)\s*(?:gb|tb)\s*(?:egress|traffic|transfer)")

    parts: List[str] = []
    if compute:
        parts.append(f"compute: {compute} nodes")
    if storage:
        parts.append(f"storage: {storage}")
    if traffic:
        parts.append(f"egress: {traffic}")

    return "; ".join(parts) if parts else "no structured sizing detected"


def _invoke_llm(message: str, providers: List[str]) -> Optional[str]:
    """Call the OpenAI-compatible proxy for multi-cloud pricing."""
    try:
        from app.core.config import settings
        from app.core.chat_runtime_config import get_chat_runtime_settings

        runtime = get_chat_runtime_settings()
        base_url = str(runtime.get("OLLAMA_BASE_URL", settings.OLLAMA_BASE_URL)).rstrip("/")
        model_name = str(runtime.get("OLLAMA_MODEL", settings.OLLAMA_MODEL))
        temperature = float(runtime.get("CHAT_AGENT_LLM_TEMPERATURE", settings.CHAT_AGENT_LLM_TEMPERATURE))
        max_tokens = int(runtime.get("CHAT_AGENT_LLM_MAX_TOKENS", settings.CHAT_AGENT_LLM_MAX_TOKENS))

        endpoint = f"{base_url}/v1/chat/completions"
        provider_text = ", ".join(p.upper() for p in providers)
        prompt = (
            f"You are a cloud pricing expert with knowledge of {provider_text} pricing.\n"
            "Provide a structured multi-cloud cost comparison for the user's request.\n"
            "Rules:\n"
            f"1) Compare {provider_text} where relevant.\n"
            "2) Give specific dollar range estimates per month for each provider.\n"
            "3) Break down by cost category (compute, storage, database, network).\n"
            "4) State all assumptions (region, instance type, on-demand vs reserved).\n"
            "5) Highlight which provider is most cost-effective and why.\n"
            "6) Mention what additional info would sharpen the estimate.\n"
            "7) Keep answer concise and structured.\n"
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
    providers = _pick_providers(message or "")
    provider_text = ", ".join(p.upper() for p in providers)
    workload = _workload_summary(message or "")

    # Try LLM-powered estimation
    llm_response = _invoke_llm(message, providers)
    if llm_response:
        return {
            "response": f"[cloud-pricing]\n\n{llm_response}",
            "project_id": project_id,
            "user_id": user_id,
            "confidence": "medium",
            "providers_compared": providers,
            "estimation_source": "llm",
        }

    # Fallback: structured scaffold with parsed workload hints
    response = (
        f"[cloud-pricing] Multi-cloud estimate scaffold (LLM unavailable)\n"
        f"- Providers in scope: {provider_text}\n"
        f"- Parsed workload hints: {workload}\n"
        "- Cost buckets to fill: compute, storage, database, egress/network, managed services\n"
        "- Pricing strategy: compare on-demand baseline, then reserved/commitment discounts\n"
        "- Next input needed: region, runtime profile (24x7 vs burst), HA requirements, monthly traffic\n"
        "- Tip: ask follow-up like 'compare aws vs azure for 4 vm 2tb storage 5tb egress in singapore'"
    )

    return {
        "response": response,
        "project_id": project_id,
        "user_id": user_id,
        "confidence": "low",
        "providers_compared": providers,
        "estimation_source": "rule_based_fallback",
    }
