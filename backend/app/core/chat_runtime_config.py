"""Runtime-overridable chat/LLM configuration.

This module allows selected chat settings to be loaded from a JSON file at runtime.
If `CHAT_RUNTIME_CONFIG_FILE` is unset or unreadable, environment/settings values are used.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from .config import settings


_ALLOWED_KEYS = {
    "CHAT_MODE",
    "CHAT_LOCAL_SKILL",
    "CHAT_LOCAL_SKILLS",
    "CHAT_LOCAL_SKILL_POLICY",
    "CHAT_FORCED_SKILL_POLICY",
    "CHAT_AGENT_ENGINE",
    "CHAT_AGENT_LLM_PROVIDER",
    "CHAT_AGENT_LLM_TEMPERATURE",
    "CHAT_AGENT_LLM_MAX_TOKENS",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
}


def _coerce_value(key: str, value: Any) -> Any:
    if key == "CHAT_AGENT_LLM_TEMPERATURE":
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(settings.CHAT_AGENT_LLM_TEMPERATURE)

    if key == "CHAT_AGENT_LLM_MAX_TOKENS":
        try:
            return int(value)
        except (TypeError, ValueError):
            return int(settings.CHAT_AGENT_LLM_MAX_TOKENS)

    if value is None:
        return ""
    return str(value)


def get_chat_runtime_settings() -> Dict[str, Any]:
    """Return effective chat settings, optionally overridden by runtime JSON config."""
    merged: Dict[str, Any] = {
        "CHAT_MODE": settings.CHAT_MODE,
        "CHAT_LOCAL_SKILL": settings.CHAT_LOCAL_SKILL or "",
        "CHAT_LOCAL_SKILLS": settings.CHAT_LOCAL_SKILLS or "",
        "CHAT_LOCAL_SKILL_POLICY": settings.CHAT_LOCAL_SKILL_POLICY,
        "CHAT_FORCED_SKILL_POLICY": settings.CHAT_FORCED_SKILL_POLICY,
        "CHAT_AGENT_ENGINE": settings.CHAT_AGENT_ENGINE,
        "CHAT_AGENT_LLM_PROVIDER": settings.CHAT_AGENT_LLM_PROVIDER,
        "CHAT_AGENT_LLM_TEMPERATURE": settings.CHAT_AGENT_LLM_TEMPERATURE,
        "CHAT_AGENT_LLM_MAX_TOKENS": settings.CHAT_AGENT_LLM_MAX_TOKENS,
        "OLLAMA_BASE_URL": settings.OLLAMA_BASE_URL,
        "OLLAMA_MODEL": settings.OLLAMA_MODEL,
    }

    config_path = (settings.CHAT_RUNTIME_CONFIG_FILE or "").strip()
    if not config_path:
        merged["__runtime_config_path"] = None
        merged["__runtime_config_loaded"] = False
        return merged

    resolved_path = os.path.abspath(config_path)
    merged["__runtime_config_path"] = resolved_path
    merged["__runtime_config_loaded"] = False

    if not os.path.exists(resolved_path):
        return merged

    try:
        with open(resolved_path, "r", encoding="utf-8") as fp:
            payload = json.load(fp)
    except Exception:
        return merged

    if not isinstance(payload, dict):
        return merged

    for raw_key, raw_value in payload.items():
        key = str(raw_key).strip().upper()
        if key not in _ALLOWED_KEYS:
            continue
        merged[key] = _coerce_value(key, raw_value)

    merged["__runtime_config_loaded"] = True
    return merged
