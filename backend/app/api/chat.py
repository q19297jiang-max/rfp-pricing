"""Chat endpoints for project-scoped AI assistant."""
from typing import List, Optional
import os
from urllib import request as urllib_request
from urllib.error import URLError, HTTPError

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from ..core.database import get_db
from ..core.config import settings
from ..core.chat_runtime_config import get_chat_runtime_settings
from ..core.security import get_current_user_id, Permission, has_permission
from ..models import User, Project
from ..services.chat_service import chat_service

router = APIRouter()


class ChatRequest(BaseModel):
    message: str


class PricingResult(BaseModel):
    sku: Optional[str] = None
    matched_item: Optional[str] = None
    quantity: Optional[str] = None
    unit_price: Optional[str] = None
    currency: Optional[str] = None
    total_price: Optional[str] = None
    formula: Optional[str] = None


class SourceAttribution(BaseModel):
    source_type: str
    source_ref: str
    evidence_snippet: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    pricing_result: Optional[PricingResult] = None
    sources: Optional[List[SourceAttribution]] = None
    fallback_used: Optional[bool] = None
    confidence: Optional[str] = None
    agent_mode: Optional[str] = None
    agent_trace: Optional[List[str]] = None
    skill_invoked: Optional[bool] = None
    skill_alias: Optional[str] = None
    skill_module: Optional[str] = None
    execution_policy: Optional[str] = None
    execution_policy_effective: Optional[str] = None
    llm_used: Optional[bool] = None
    llm_provider: Optional[str] = None


class ChatHealthResponse(BaseModel):
    service_build: str
    chat_mode: str
    agent_engine: str
    llm_provider: str
    llm_provider_effective: str
    ollama_base_url: str
    ollama_model: str
    local_skill_policy: str
    forced_skill_policy: str
    local_skills: List[str]
    local_skills_count: int
    ollama_reachable: bool
    ollama_model_available: Optional[bool] = None
    ollama_model_running: Optional[bool] = None
    db_connected: bool
    db_write_path_ready: bool
    db_write_path: Optional[str] = None
    runtime_config_file: Optional[str] = None
    runtime_config_loaded: bool = False
    issues: List[str]


def _extract_sqlite_file_path(database_url: str) -> Optional[str]:
    if not database_url.startswith("sqlite:///"):
        return None

    raw_path = database_url.replace("sqlite:///", "", 1)
    if raw_path.startswith("/"):
        return raw_path

    return os.path.abspath(raw_path)


def _check_ollama_status(base_url: str, model_name: str) -> tuple[bool, Optional[bool], Optional[bool], List[str]]:
    issues: List[str] = []
    reachable = False
    model_available: Optional[bool] = None
    model_running: Optional[bool] = None

    tags_url = f"{base_url.rstrip('/')}/api/tags"
    ps_url = f"{base_url.rstrip('/')}/api/ps"

    try:
        req = urllib_request.Request(tags_url, method="GET")
        with urllib_request.urlopen(req, timeout=3) as resp:
            payload = resp.read().decode("utf-8")

        import json

        parsed = json.loads(payload)
        models = parsed.get("models") if isinstance(parsed, dict) else []
        model_names = {
            str(item.get("name", "")).strip()
            for item in (models or [])
            if isinstance(item, dict)
        }

        reachable = True
        model_available = model_name in model_names
        if model_available is False:
            issues.append(f"Model '{model_name}' not found in Ollama tags")
    except (URLError, HTTPError, TimeoutError, ValueError) as exc:
        issues.append(f"Ollama not reachable at {base_url}: {exc}")
        return reachable, model_available, model_running, issues

    try:
        req = urllib_request.Request(ps_url, method="GET")
        with urllib_request.urlopen(req, timeout=3) as resp:
            payload = resp.read().decode("utf-8")

        import json

        parsed = json.loads(payload)
        running_models = parsed.get("models") if isinstance(parsed, dict) else []
        running_names = {
            str(item.get("name", "")).strip()
            for item in (running_models or [])
            if isinstance(item, dict)
        }
        model_running = model_name in running_names
    except (URLError, HTTPError, TimeoutError, ValueError) as exc:
        issues.append(f"Unable to query running models from Ollama: {exc}")

    return reachable, model_available, model_running, issues


@router.post("/projects/{project_id}/chat", response_model=ChatResponse)
async def project_chat(
    project_id: int,
    req: ChatRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")

    if not has_permission(user.role, Permission.READ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # delegate to chat service
    result = await chat_service.chat(project_id, current_user_id, req.message, db=db)

    # normalize result to expected shape
    if isinstance(result, dict) and "response" in result:
        payload = {"response": str(result["response"])}
        for key in (
            "pricing_result",
            "sources",
            "fallback_used",
            "confidence",
            "skill_invoked",
            "skill_alias",
            "skill_module",
            "execution_policy",
            "execution_policy_effective",
            "llm_used",
            "llm_provider",
        ):
            if key in result:
                payload[key] = result[key]
        if "agent_mode" in result:
            payload["agent_mode"] = result["agent_mode"]
        if "agent_trace" in result:
            payload["agent_trace"] = result["agent_trace"]
        return ChatResponse(**payload)
    return ChatResponse(response=str(result))


@router.get("/chat/health", response_model=ChatHealthResponse)
async def chat_health(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == current_user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")

    if not has_permission(user.role, Permission.READ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    issues: List[str] = []
    runtime = get_chat_runtime_settings()

    db_connected = True
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_connected = False
        issues.append(f"Database connectivity check failed: {exc}")

    db_write_path_ready = True
    db_write_path: Optional[str] = None
    sqlite_path = _extract_sqlite_file_path(settings.DATABASE_URL)
    if sqlite_path:
        db_write_path = sqlite_path
        target_dir = os.path.dirname(sqlite_path) or "."

        if os.path.exists(sqlite_path):
            db_write_path_ready = os.access(sqlite_path, os.W_OK)
        else:
            db_write_path_ready = os.path.isdir(target_dir) and os.access(target_dir, os.W_OK)

        if not db_write_path_ready:
            issues.append(f"SQLite path is not writable: {sqlite_path}")

    local_registry = chat_service._parse_local_skill_registry()
    local_skill_keys = sorted(local_registry.keys())

    chat_mode = str(runtime.get("CHAT_MODE") or "").strip()
    agent_engine = str(runtime.get("CHAT_AGENT_ENGINE") or "").strip()
    llm_provider = str(runtime.get("CHAT_AGENT_LLM_PROVIDER") or "").strip()
    llm_provider_effective = str(chat_service._effective_llm_provider() or "").strip()
    local_skill_policy = str(runtime.get("CHAT_LOCAL_SKILL_POLICY") or "").strip()
    forced_skill_policy = str(runtime.get("CHAT_FORCED_SKILL_POLICY") or "").strip()
    ollama_base_url = str(runtime.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip()
    ollama_model = str(runtime.get("OLLAMA_MODEL") or "").strip()
    ollama_reachable, ollama_model_available, ollama_model_running, ollama_issues = _check_ollama_status(
        ollama_base_url,
        ollama_model,
    )
    issues.extend(ollama_issues)

    if llm_provider.lower() == "ollama" and not ollama_reachable:
        issues.append("CHAT_AGENT_LLM_PROVIDER is ollama but Ollama endpoint is unreachable")

    if agent_engine.lower() != "llm":
        issues.append("CHAT_AGENT_ENGINE is not 'llm'; AI synthesis via model may be skipped")

    return ChatHealthResponse(
        service_build="chat-service-direct-skill-fallback-v3",
        chat_mode=chat_mode,
        agent_engine=agent_engine,
        llm_provider=llm_provider,
        llm_provider_effective=llm_provider_effective,
        ollama_base_url=ollama_base_url,
        ollama_model=ollama_model,
        local_skill_policy=local_skill_policy,
        forced_skill_policy=forced_skill_policy,
        local_skills=local_skill_keys,
        local_skills_count=len(local_skill_keys),
        ollama_reachable=ollama_reachable,
        ollama_model_available=ollama_model_available,
        ollama_model_running=ollama_model_running,
        db_connected=db_connected,
        db_write_path_ready=db_write_path_ready,
        db_write_path=db_write_path,
        runtime_config_file=runtime.get("__runtime_config_path"),
        runtime_config_loaded=bool(runtime.get("__runtime_config_loaded")),
        issues=issues,
    )
