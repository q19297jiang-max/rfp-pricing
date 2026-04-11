"""Catalog browsing local skill for quick SKU listing."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


TERM_EXPANSIONS = {
    "vm": ["virtual", "machine", "compute", "server", "ec2"],
    "k8s": ["kubernetes", "container"],
    "db": ["database", "sql", "postgres", "mysql"],
    "lb": ["load", "balancer"],
}


def _format_money_m(value: float) -> str:
    return f"{(value / 1000000):.2f}M"


def _tokens(message: str) -> List[str]:
    raw = re.findall(r"[A-Za-z0-9_-]{2,}", message.lower())
    stopwords = {"show", "list", "catalog", "sku", "pricing", "for", "the", "and", "with", "please"}
    tokens = [token for token in raw if token not in stopwords]
    expanded: List[str] = []
    for token in tokens:
        expanded.append(token)
        expanded.extend(TERM_EXPANSIONS.get(token, []))

    deduped: List[str] = []
    seen = set()
    for token in expanded:
        if token in seen:
            continue
        seen.add(token)
        deduped.append(token)
    return deduped


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    if db is None:
        return {
            "response": "[catalog-skill] Database session is unavailable.",
            "project_id": project_id,
            "user_id": user_id,
        }

    try:
        from ..models import PricingItem
    except Exception:
        return {
            "response": "[catalog-skill] Pricing model import failed.",
            "project_id": project_id,
            "user_id": user_id,
        }

    base_query = db.query(PricingItem).filter(PricingItem.is_active.is_(True))
    query = base_query
    terms = _tokens(message or "")
    for term in terms[:3]:
        like = f"%{term}%"
        query = query.filter(
            (PricingItem.sku.ilike(like))
            | (PricingItem.name.ilike(like))
            | (PricingItem.description.ilike(like))
            | (PricingItem.vendor.ilike(like))
        )

    items = query.order_by(PricingItem.sku.asc()).limit(10).all()
    if not items:
        if terms:
            suggestions = base_query.order_by(PricingItem.sku.asc()).limit(8).all()
            if suggestions:
                lines = []
                for item in suggestions:
                    sku = item.sku or "N/A"
                    name = item.name or "Unnamed"
                    vendor = item.vendor or "Unknown"
                    currency = item.currency or "USD"
                    price = f"{item.price:.2f}" if item.price is not None else "N/A"
                    lines.append(f"{sku} | {name} | {vendor} | {price} {currency}")
                return {
                    "response": (
                        "[catalog-skill] No exact match found for your query. "
                        "Here are active catalog items you can pick from:\n- "
                        + "\n- ".join(lines)
                    ),
                    "project_id": project_id,
                    "user_id": user_id,
                }

        return {
            "response": "[catalog-skill] No matching active catalog items found.",
            "project_id": project_id,
            "user_id": user_id,
        }

    lines = []
    for item in items:
        sku = item.sku or "N/A"
        name = item.name or "Unnamed"
        vendor = item.vendor or "Unknown"
        currency = item.currency or "USD"
        price = _format_money_m(float(item.price)) if item.price is not None else "N/A"
        lines.append(f"{sku} | {name} | {vendor} | {price} {currency}")

    return {
        "response": "[catalog-skill] Top catalog matches:\n- " + "\n- ".join(lines),
        "project_id": project_id,
        "user_id": user_id,
    }
