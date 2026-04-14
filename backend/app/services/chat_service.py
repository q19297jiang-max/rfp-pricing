from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import importlib
import json
import logging
import pkgutil
import re
from urllib import request as urllib_request
from urllib.error import HTTPError
from typing import Any, Dict, List, Literal, Optional
import inspect
from sqlalchemy.orm import Session
from ..core.config import settings
from ..core.chat_runtime_config import get_chat_runtime_settings
from ..models import Document, PricingItem


logger = logging.getLogger(__name__)


@dataclass
class AgentDecision:
    route: Literal["common", "skill", "sku"]
    reason: str
    forced_skill_alias: Optional[str] = None
    selected_skill_alias: Optional[str] = None


class ChatService:
    """Simple chat service abstraction that delegates to a local skill when configured.

    The selected skill module must expose an async or sync `chat` callable
    accepting `(project_id: int, user_id: int, message: str)` and returning
    a dict or string. Skill selection supports:
    - `CHAT_LOCAL_SKILL` for the default single-module path.
    - `CHAT_LOCAL_SKILLS` for multi-skill routing via aliases.
    - `/skill <alias> <message>` to target a configured skill explicitly.

    When no local skill is configured the service returns a deterministic
    fallback response.
    """

    _PRICING_KEYWORDS = (
        "price",
        "pricing",
        "cost",
        "quote",
        "quotation",
        "how much",
        "sku",
        "vm",
        "server",
    )

    _STOPWORDS = {
        "the",
        "a",
        "an",
        "for",
        "and",
        "or",
        "to",
        "of",
        "in",
        "on",
        "with",
        "what",
        "is",
        "are",
        "price",
        "pricing",
        "cost",
        "quote",
        "quotation",
        "please",
        "need",
        "give",
        "me",
        "how",
        "much",
    }

    def _runtime_settings(self) -> Dict[str, Any]:
        return get_chat_runtime_settings()

    def _runtime_value(self, key: str, default: Any = None) -> Any:
        runtime = self._runtime_settings()
        return runtime.get(key, default)

    def _is_sku_query(self, message: str) -> bool:
        lowered = (message or "").lower()
        if "sku" in lowered:
            return True
        return self._is_pricing_question(message)

    def _is_skill_intent_hint(self, message: str) -> bool:
        lowered = (message or "").lower()
        hints = (
            "use skill",
            "run skill",
            "call skill",
            "invoke skill",
            "/skill",
            "aws-cost-expert",
            "cloud-pricing",
            "catalog",
            "rfp",
        )
        return any(token in lowered for token in hints)

    def _build_agent_plan(self, message: str) -> Dict[str, Any]:
        pricing_intent = self._is_pricing_question(message)
        normalized = message.lower()
        asks_for_context = any(token in normalized for token in ("why", "source", "document", "evidence", "context"))
        local_reasoning_required = not pricing_intent

        return {
            "intent": "pricing" if pricing_intent else "general",
            "requires_catalog_lookup": pricing_intent,
            "requires_document_lookup": pricing_intent or asks_for_context,
            "requires_local_reasoning": local_reasoning_required,
            "trace": [
                "intent:pricing" if pricing_intent else "intent:general",
                f"document_context_requested:{asks_for_context}",
                f"requires_local_reasoning:{local_reasoning_required}",
            ],
        }

    def _attach_agent_metadata(
        self,
        payload: Dict[str, Any],
        *,
        mode: str,
        trace: List[str],
    ) -> Dict[str, Any]:
        enriched = dict(payload)
        enriched["agent_mode"] = mode
        enriched["agent_trace"] = trace
        return enriched

    def _is_pricing_question(self, message: str) -> bool:
        text = message.lower()
        return any(keyword in text for keyword in self._PRICING_KEYWORDS)

    def _extract_quantity(self, message: str) -> Decimal:
        patterns = [
            r"\b(\d+(?:\.\d+)?)\s*(?:x|times)?\s*(?:servers?|vms?|virtual\s+machines?|instances?|units?)\b",
            r"\b(?:for|need|with)\s+(\d+(?:\.\d+)?)\b",
        ]
        for pattern in patterns:
            match = re.search(pattern, message, flags=re.IGNORECASE)
            if not match:
                continue
            try:
                value = Decimal(match.group(1))
                if value > 0:
                    return value
            except (InvalidOperation, TypeError):
                continue
        return Decimal("1")

    def _extract_sku_hint(self, message: str) -> Optional[str]:
        direct = re.search(r"\bsku\s*[:\-]?\s*([A-Za-z0-9._-]+)\b", message, flags=re.IGNORECASE)
        if direct:
            return direct.group(1).strip()
        return None

    # Common English compound words / technical terms that look like SKU patterns
    # but are NOT product SKUs. Filtered out in _extract_sku_mentions.
    _SKU_STOPWORDS = frozenset({
        "high-availability", "high-performance", "high-throughput",
        "low-latency", "low-cost", "low-power",
        "real-time", "near-real-time", "near-realtime",
        "on-demand", "on-premise", "on-premises",
        "end-to-end", "end-user",
        "cross-region", "multi-region", "multi-cloud", "multi-az",
        "auto-scaling", "auto-failover",
        "long-term", "short-term",
        "cost-effective", "cost-efficient",
        "best-effort",
        "aws-cost-expert", "cloud-pricing",
        # AWS/Azure/GCP regions
        "us-east-1", "us-east-2", "us-west-1", "us-west-2",
        "eu-west-1", "eu-west-2", "eu-west-3", "eu-central-1",
        "ap-southeast-1", "ap-southeast-2", "ap-northeast-1", "ap-northeast-2",
        "ap-south-1", "sa-east-1", "ca-central-1",
        "eastus", "eastus2", "westus", "westus2", "westeurope", "northeurope",
        "southeastasia", "eastasia",
        "us-central1", "europe-west1", "asia-east1", "asia-southeast1",
    })

    def _extract_sku_mentions(self, message: str) -> List[str]:
        mentions: List[str] = []

        explicit = re.findall(r"\bsku\s*[:\-]?\s*([A-Za-z0-9._-]+)\b", message, flags=re.IGNORECASE)
        for sku in explicit:
            candidate = sku.strip()
            if candidate:
                mentions.append(candidate)

        # Only match tokenized patterns that look like real product SKUs:
        # must contain at least one digit OR be explicitly prefixed with "sku"
        tokenized = re.findall(r"\b[A-Za-z]{2,}[A-Za-z0-9]*[-_][A-Za-z0-9._-]*\b", message)
        for sku in tokenized:
            candidate = sku.strip()
            if not candidate:
                continue
            # Skip common English compound words
            if candidate.lower() in self._SKU_STOPWORDS:
                continue
            # Only treat hyphenated/underscored tokens as SKUs if they contain a digit
            # (real SKUs almost always have digits: t3.medium, EC2-001, CARD-PRE-001, etc.)
            if not any(ch.isdigit() for ch in candidate):
                continue
            mentions.append(candidate)

        normalized: List[str] = []
        seen = set()
        for sku in mentions:
            key = sku.lower()
            if key in seen:
                continue
            seen.add(key)
            normalized.append(sku)

        return normalized

    def _extract_quantity_for_sku(self, message: str, sku: str, default_quantity: Decimal) -> Decimal:
        escaped = re.escape(sku)
        patterns = [
            rf"\b(\d+(?:\.\d+)?)\s*(?:x|\*)\s*(?:[A-Za-z ]{{0,24}}\s+)?(?:sku\s*)?{escaped}\b",
            rf"\b(?:sku\s*)?{escaped}\b\s*(?:x|\*)\s*(\d+(?:\.\d+)?)",
            rf"\b(?:sku\s*)?{escaped}\b\s*(?:qty|quantity)\s*[:=]?\s*(\d+(?:\.\d+)?)",
        ]

        for pattern in patterns:
            match = re.search(pattern, message, flags=re.IGNORECASE)
            if not match:
                continue
            try:
                value = Decimal(match.group(1))
                if value > 0:
                    return value
            except (InvalidOperation, TypeError):
                continue

        return default_quantity

    def _extract_search_tokens(self, message: str) -> List[str]:
        tokens = []
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,}", message.lower()):
            if token in self._STOPWORDS:
                continue
            tokens.append(token)
        return list(dict.fromkeys(tokens))

    def _sanitize_text_line(self, value: str) -> str:
        cleaned = "".join(ch if ch.isprintable() else " " for ch in value)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _is_human_readable_line(self, value: str) -> bool:
        if not value or len(value) < 8:
            return False

        alnum_count = sum(1 for ch in value if ch.isalnum())
        if alnum_count < 4:
            return False

        symbol_count = sum(1 for ch in value if not ch.isalnum() and not ch.isspace())
        return symbol_count <= len(value) * 0.35

    def _score_pricing_item(self, item: PricingItem, sku_hint: Optional[str], tokens: List[str]) -> int:
        score = 0
        sku = (item.sku or "").lower()
        name = (item.name or "").lower()
        description = (item.description or "").lower()
        vendor = (item.vendor or "").lower()
        searchable = f"{sku} {name} {description} {vendor}"

        if sku_hint:
            sku_hint_lower = sku_hint.lower()
            if sku == sku_hint_lower:
                return 100
            if sku_hint_lower in searchable:
                score += 10

        for token in tokens:
            if token in searchable:
                score += 1

        if "server" in tokens or "vm" in tokens:
            vm_aliases = ("server", "vm", "virtual machine", "compute", "instance")
            if any(alias in searchable for alias in vm_aliases):
                score += 2

        return score

    def _format_decimal(self, value: Decimal, places: int = 2) -> str:
        quantizer = Decimal("1") if places == 0 else Decimal(f"1.{'0' * places}")
        return f"{value.quantize(quantizer)}"

    def _format_money_m(self, value: Decimal, places: int = 2) -> str:
        million_value = value / Decimal("1000000")
        return f"{self._format_decimal(million_value, places=places)}M"

    def _build_pricing_line(
        self,
        *,
        sku: Optional[str],
        name: str,
        quantity: Decimal,
        unit_price: Decimal,
        currency: str,
        source_type: str,
        source_ref: str,
        evidence: str,
    ) -> Dict[str, Any]:
        quantity_str = (
            self._format_decimal(quantity, places=0)
            if quantity == quantity.to_integral_value()
            else self._format_decimal(quantity)
        )
        unit_price_str = self._format_decimal(unit_price)
        line_total = unit_price * quantity
        line_total_str = self._format_decimal(line_total)
        return {
            "sku": sku,
            "name": name,
            "quantity": quantity,
            "quantity_str": quantity_str,
            "unit_price": unit_price,
            "unit_price_str": unit_price_str,
            "currency": currency.upper(),
            "line_total": line_total,
            "line_total_str": line_total_str,
            "formula": f"{quantity_str} * {unit_price_str} = {line_total_str}",
            "source_type": source_type,
            "source_ref": source_ref,
            "evidence": evidence,
        }

    def _extract_requested_items(self, message: str, default_quantity: Decimal) -> List[Dict[str, Any]]:
        sku_mentions = self._extract_sku_mentions(message)
        if not sku_mentions:
            return []

        requests: List[Dict[str, Any]] = []
        single_default = default_quantity if len(sku_mentions) == 1 else Decimal("1")
        for sku in sku_mentions:
            requests.append(
                {
                    "sku": sku,
                    "quantity": self._extract_quantity_for_sku(message, sku, single_default),
                }
            )

        return requests

    def _extract_non_sku_quantified_requests(
        self,
        message: str,
        known_skus: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        known_skus = known_skus or []
        known_keys = {sku.strip().lower() for sku in known_skus if sku and sku.strip()}
        known_compact = {re.sub(r"[^a-z0-9]", "", key) for key in known_keys if key}

        requests: List[Dict[str, Any]] = []
        seen = set()

        def _append_request(qty_raw: str, label_raw: str) -> None:
            label = re.split(r",|\band\b|\bplus\b|\bwith\b|&", label_raw, maxsplit=1, flags=re.IGNORECASE)[0]
            label = re.sub(r"\s+", " ", label).strip(" ,.;:").strip()
            if not label:
                return

            label_key = label.lower()
            label_compact = re.sub(r"[^a-z0-9]", "", label_key)

            if label_key in known_keys or (label_compact and label_compact in known_compact):
                return

            if any(sku_key in label_key for sku_key in known_keys if sku_key):
                return

            if any(sku_compact and sku_compact in label_compact for sku_compact in known_compact):
                return

            try:
                quantity = Decimal(qty_raw)
            except (InvalidOperation, TypeError):
                return

            if quantity <= 0:
                return

            dedupe_key = f"{self._format_decimal(quantity)}|{label_key}"
            if dedupe_key in seen:
                return
            seen.add(dedupe_key)

            quantity_str = (
                self._format_decimal(quantity, places=0)
                if quantity == quantity.to_integral_value()
                else self._format_decimal(quantity)
            )
            requests.append(
                {
                    "label": label,
                    "label_key": label_key,
                    "quantity": quantity,
                    "quantity_str": quantity_str,
                }
            )

        clauses = re.split(r",|\band\b|\bplus\b|&", message, flags=re.IGNORECASE)
        for clause in clauses:
            normalized_clause = clause.strip()
            if not normalized_clause:
                continue
            clause_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:x|\*)?\s*([A-Za-z][A-Za-z0-9 ./_-]{1,120})", normalized_clause, flags=re.IGNORECASE)
            if clause_match:
                _append_request(clause_match.group(1), clause_match.group(2))

        patterns = [
            re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:x|\*)\s*([A-Za-z][A-Za-z0-9 ./_-]{1,96})", re.IGNORECASE),
            re.compile(r"\b(\d+(?:\.\d+)?)\s+([A-Za-z][A-Za-z0-9 ./_-]{1,96})", re.IGNORECASE),
        ]

        for pattern in patterns:
            for match in pattern.finditer(message):
                _append_request(match.group(1), match.group(2))

        return requests

    def _llm_agent_enabled(self) -> bool:
        return str(self._runtime_value("CHAT_AGENT_ENGINE", "deterministic")).lower() == "llm"

    def _effective_llm_provider(self) -> str:
        provider = str(self._runtime_value("CHAT_AGENT_LLM_PROVIDER", "openai")).strip().lower()
        chat_mode = str(self._runtime_value("CHAT_MODE", settings.CHAT_MODE)).strip().lower()
        ollama_base = str(self._runtime_value("OLLAMA_BASE_URL", "")).strip()
        ollama_model = str(self._runtime_value("OLLAMA_MODEL", "")).strip()

        # In local mode, prefer Ollama if provider is accidentally left as bedrock.
        # This prevents ai_required failures caused by stale shell environment state.
        if (
            provider == "bedrock"
            and chat_mode == "local"
            and ollama_base
            and ollama_model
        ):
            return "ollama"

        return provider

    def _active_catalog_skus(self, db: Session, limit: int = 250) -> List[str]:
        rows = (
            db.query(PricingItem)
            .filter(PricingItem.is_active.is_(True))
            .filter(PricingItem.sku.isnot(None))
            .all()
        )
        skus: List[str] = []
        seen = set()
        for row in rows:
            sku = str(row.sku or "").strip()
            if not sku:
                continue
            key = sku.lower()
            if key in seen:
                continue
            seen.add(key)
            skus.append(sku)
            if len(skus) >= limit:
                break
        return skus

    def _extract_json_object(self, raw_text: str) -> Optional[Dict[str, Any]]:
        if not raw_text:
            return None

        cleaned = raw_text.strip()
        fenced = re.search(r"```json\s*(\{[\s\S]*?\})\s*```", cleaned, flags=re.IGNORECASE)
        if fenced:
            cleaned = fenced.group(1).strip()

        try:
            payload = json.loads(cleaned)
            return payload if isinstance(payload, dict) else None
        except Exception:
            pass

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                payload = json.loads(cleaned[start : end + 1])
                return payload if isinstance(payload, dict) else None
            except Exception:
                return None
        return None

    def _invoke_bedrock_planner(self, prompt: str) -> Optional[str]:
        try:
            boto3_module = __import__("boto3")
            client = boto3_module.client("bedrock-runtime", region_name=settings.BEDROCK_REGION)
            max_tokens = int(self._runtime_value("CHAT_AGENT_LLM_MAX_TOKENS", settings.CHAT_AGENT_LLM_MAX_TOKENS))
            temperature = float(self._runtime_value("CHAT_AGENT_LLM_TEMPERATURE", settings.CHAT_AGENT_LLM_TEMPERATURE))
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
            }

            response = client.invoke_model(
                modelId=settings.BEDROCK_MODEL_ID,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(body),
            )
            payload = json.loads(response["body"].read())
            content = payload.get("content") or []
            text_parts = [chunk.get("text", "") for chunk in content if isinstance(chunk, dict)]
            text = "\n".join(part for part in text_parts if part).strip()
            return text or None
        except Exception:
            return None

    def _invoke_ollama_planner(self, prompt: str, *, think: bool = False) -> Optional[str]:
        try:
            base_url = str(self._runtime_value("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
            model_name = str(self._runtime_value("OLLAMA_MODEL", settings.OLLAMA_MODEL))
            temperature = float(self._runtime_value("CHAT_AGENT_LLM_TEMPERATURE", settings.CHAT_AGENT_LLM_TEMPERATURE))
            timeout_seconds = 180

            chat_endpoint = f"{base_url}/api/chat"
            chat_payload: Dict[str, Any] = {
                "model": model_name,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                "stream": False,
                "options": {
                    "temperature": temperature,
                },
                "keep_alive": "10m",
                "think": think,
            }

            req = urllib_request.Request(
                chat_endpoint,
                data=json.dumps(chat_payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib_request.urlopen(req, timeout=timeout_seconds) as resp:
                    body = resp.read().decode("utf-8")

                parsed = json.loads(body)
                message = parsed.get("message") if isinstance(parsed, dict) else None
                if isinstance(message, dict):
                    text = str(message.get("content") or "").strip()
                    # Strip <think>...</think> reasoning blocks from model output
                    text = re.sub(r"<think>[\s\S]*?</think>\s*", "", text).strip()
                    if text:
                        return text
            except HTTPError as exc:
                if exc.code != 404:
                    raise

            generate_endpoint = f"{base_url}/api/generate"
            generate_payload = {
                "model": model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temperature,
                },
                "keep_alive": "10m",
            }

            req = urllib_request.Request(
                generate_endpoint,
                data=json.dumps(generate_payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib_request.urlopen(req, timeout=timeout_seconds) as resp:
                body = resp.read().decode("utf-8")

            parsed = json.loads(body)
            if isinstance(parsed, dict):
                text = str(parsed.get("response") or "").strip()
                if text:
                    return text
            return None
        except Exception as exc:
            logger.warning("Ollama planner call failed: %s", exc)
            return None

    def _invoke_openai_planner(self, prompt: str) -> Optional[str]:
        """Call an OpenAI-compatible /v1/chat/completions endpoint (e.g. local proxy)."""
        try:
            base_url = str(self._runtime_value("OLLAMA_BASE_URL", "http://localhost:4141")).rstrip("/")
            model_name = str(self._runtime_value("OLLAMA_MODEL", settings.OLLAMA_MODEL))
            temperature = float(self._runtime_value("CHAT_AGENT_LLM_TEMPERATURE", settings.CHAT_AGENT_LLM_TEMPERATURE))
            max_tokens = int(self._runtime_value("CHAT_AGENT_LLM_MAX_TOKENS", settings.CHAT_AGENT_LLM_MAX_TOKENS))
            timeout_seconds = 180

            endpoint = f"{base_url}/v1/chat/completions"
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
            with urllib_request.urlopen(req, timeout=timeout_seconds) as resp:
                body = resp.read().decode("utf-8")

            parsed = json.loads(body)
            choices = parsed.get("choices") if isinstance(parsed, dict) else None
            if choices and isinstance(choices, list):
                content = (choices[0].get("message") or {}).get("content") or ""
                text = str(content).strip()
                if text:
                    return text
            return None
        except Exception as exc:
            logger.warning("OpenAI-compatible planner call failed: %s", exc)
            return None

    def _invoke_llm_prompt(self, prompt: str, *, think: bool = False) -> Optional[str]:
        provider = self._effective_llm_provider()

        if provider == "bedrock":
            return self._invoke_bedrock_planner(prompt)
        if provider == "ollama":
            return self._invoke_ollama_planner(prompt, think=think)
        if provider == "openai":
            return self._invoke_openai_planner(prompt)
        return None

    def _effective_local_skill_policy(self, *, forced_skill: bool) -> str:
        if forced_skill:
            raw = str(self._runtime_value("CHAT_FORCED_SKILL_POLICY", "ai_required")).strip().lower()
        else:
            raw = str(self._runtime_value("CHAT_LOCAL_SKILL_POLICY", "ai_required")).strip().lower()

        if raw not in {"ai_required", "ai_preferred", "skill_only"}:
            return "ai_preferred"
        return raw

    def _resolve_local_skill_target(self, message: str) -> tuple[Optional[str], Optional[str]]:
        requested_alias, _ = self._extract_skill_alias(message)
        registry = self._parse_local_skill_registry()
        raw_multi_skills = str(self._runtime_value("CHAT_LOCAL_SKILLS", "")).strip()

        if requested_alias:
            return requested_alias, registry.get(requested_alias)

        default_path = str(self._runtime_value("CHAT_LOCAL_SKILL", "")).strip()
        if default_path:
            alias = next((name for name, path in registry.items() if path == default_path), None)
            if alias:
                return alias, default_path

            # When CHAT_LOCAL_SKILLS is explicitly configured, prefer that registry
            # instead of a stale CHAT_LOCAL_SKILL value inherited from older configs.
            if not raw_multi_skills:
                alias = default_path.rsplit(".", 1)[-1].strip().lower()
                return alias, default_path

        if len(registry) == 1:
            alias, module_path = next(iter(registry.items()))
            return alias, module_path

        return None, None

    def _serialize_skill_payload(self, payload: Any) -> str:
        if isinstance(payload, dict):
            try:
                return json.dumps(payload, ensure_ascii=False)
            except Exception:
                return str(payload)
        return str(payload)

    def _synthesize_local_skill_response(
        self,
        *,
        user_message: str,
        skill_alias: str,
        skill_module: str,
        skill_payload: Dict[str, Any],
    ) -> Optional[str]:
        prompt = (
            "You are the final response synthesizer for a skill-executing assistant.\n"
            "The skill has already run. Use the skill output as the primary source of truth.\n"
            "Rules:\n"
            "1) Do not invent numbers, SKUs, or claims not present in skill output.\n"
            "2) If data is missing, explicitly list what is missing and ask a concise follow-up.\n"
            "3) Keep answer concise and directly address the user question.\n"
            "4) Preserve important caveats/assumptions from the skill output.\n"
            "Output plain text only.\n"
            f"skill_alias={skill_alias}\n"
            f"skill_module={skill_module}\n"
            f"user_message={user_message}\n"
            f"skill_output={self._serialize_skill_payload(skill_payload)}"
        )

        text = self._invoke_llm_prompt(prompt, think=False)
        if not text:
            return None
        return text.strip() or None

    def _llm_plan_pricing_actions(
        self,
        *,
        db: Session,
        message: str,
        default_quantity: Decimal,
    ) -> Optional[List[Dict[str, Any]]]:
        if not self._llm_agent_enabled():
            return None
        provider = self._effective_llm_provider()
        if provider not in {"bedrock", "ollama", "openai"}:
            return None

        catalog_skus = self._active_catalog_skus(db)
        if not catalog_skus:
            return None

        explicit_skus = self._extract_sku_mentions(message)
        if not explicit_skus:
            return None

        explicit_sku_keys = {sku.lower() for sku in explicit_skus}
        explicit_catalog_skus = [
            sku for sku in catalog_skus if sku.lower() in explicit_sku_keys
        ]
        if not explicit_catalog_skus:
            return None

        prompt = (
            "You are a pricing planning agent. Convert the user request into STRICT JSON only.\n"
            "Business policy: only use provided explicit_skus from the user message; do not invent SKUs and do not map generic descriptors to SKUs.\n"
            "If quantity is not explicit, use default_quantity.\n"
            "Output schema exactly:\n"
            "{\n"
            "  \"actions\": [\n"
            "    {\"sku\": \"<one sku from explicit_skus>\", \"quantity\": <positive number>}\n"
            "  ]\n"
            "}\n"
            "No markdown, no explanation, no extra keys.\n"
            f"default_quantity={self._format_decimal(default_quantity, places=0) if default_quantity == default_quantity.to_integral_value() else self._format_decimal(default_quantity)}\n"
            f"explicit_skus={explicit_catalog_skus}\n"
            f"user_message={message}"
        )

        raw_text = self._invoke_llm_prompt(prompt, think=False)
        parsed = self._extract_json_object(raw_text or "")
        if not parsed:
            return None

        actions_raw = parsed.get("actions")
        if not isinstance(actions_raw, list):
            return None

        allowed = {sku.lower(): sku for sku in explicit_catalog_skus}
        actions: List[Dict[str, Any]] = []
        seen = set()
        for action in actions_raw:
            if not isinstance(action, dict):
                continue
            sku = str(action.get("sku") or "").strip()
            if not sku:
                continue

            resolved = allowed.get(sku.lower())
            if not resolved:
                continue

            try:
                qty = Decimal(str(action.get("quantity")))
            except (InvalidOperation, TypeError):
                continue

            if qty <= 0:
                continue

            if resolved.lower() in seen:
                continue
            seen.add(resolved.lower())
            actions.append({"sku": resolved, "quantity": qty})

        return actions or None

    def _catalog_line_for_request(self, db: Session, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        sku = str(request.get("sku") or "").strip()
        if not sku:
            return None

        item = (
            db.query(PricingItem)
            .filter(PricingItem.is_active.is_(True))
            .filter(PricingItem.sku.isnot(None))
            .all()
        )

        exact = None
        for candidate in item:
            if (candidate.sku or "").lower() == sku.lower():
                exact = candidate
                break

        if exact is None:
            return None

        return self._build_pricing_line(
            sku=exact.sku,
            name=exact.name or sku,
            quantity=Decimal(request["quantity"]),
            unit_price=Decimal(exact.price),
            currency=(exact.currency or "USD"),
            source_type="catalog",
            source_ref=f"pricing_item_id={exact.id}",
            evidence=f"catalog_sku={exact.sku or 'N/A'}, item_id={exact.id}",
        )

    def _catalog_line_for_label_request(self, db: Session, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        label = str(request.get("label") or "").strip()
        if not label:
            return None

        rows = db.query(PricingItem).filter(PricingItem.is_active.is_(True)).all()
        if not rows:
            return None

        label_lower = label.lower()
        label_compact = re.sub(r"[^a-z0-9]", "", label_lower)

        exact_match: Optional[PricingItem] = None
        contains_match: Optional[PricingItem] = None
        for row in rows:
            sku = str(row.sku or "").strip()
            name = str(row.name or "").strip()
            sku_lower = sku.lower()
            name_lower = name.lower()

            if sku_lower and sku_lower == label_lower:
                exact_match = row
                break

            if name_lower and name_lower == label_lower:
                exact_match = row
                break

            name_compact = re.sub(r"[^a-z0-9]", "", name_lower)
            if (
                not contains_match
                and label_compact
                and len(label_compact) >= 8
                and name_compact
                and (label_compact in name_compact or name_compact in label_compact)
            ):
                contains_match = row

        match = exact_match or contains_match
        if match is None:
            return None

        return self._build_pricing_line(
            sku=match.sku,
            name=match.name or label,
            quantity=Decimal(request["quantity"]),
            unit_price=Decimal(match.price),
            currency=(match.currency or "USD"),
            source_type="catalog",
            source_ref=f"pricing_item_id={match.id}",
            evidence=f"catalog_name={match.name or 'N/A'}, catalog_sku={match.sku or 'N/A'}, item_id={match.id}",
        )

    def _document_line_for_request(self, db: Session, project_id: int, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        sku = str(request.get("sku") or "").strip()
        if not sku:
            return None

        docs = (
            db.query(Document)
            .filter(Document.project_id == project_id)
            .filter(Document.parse_status == "completed")
            .order_by(Document.uploaded_at.desc())
            .all()
        )

        for doc in docs:
            data = doc.extracted_data if isinstance(doc.extracted_data, dict) else {}

            pricing_items = data.get("pricing_items")
            if isinstance(pricing_items, list):
                for row in pricing_items:
                    if not isinstance(row, dict):
                        continue
                    row_sku = str(row.get("sku", "")).strip()
                    if not row_sku or row_sku.lower() != sku.lower():
                        continue

                    value = row.get("price") or row.get("unit_price")
                    if value is None:
                        continue

                    try:
                        unit_price = Decimal(str(value))
                    except InvalidOperation:
                        continue

                    if unit_price <= 0:
                        continue

                    return self._build_pricing_line(
                        sku=row_sku,
                        name=str(row.get("name") or row_sku),
                        quantity=Decimal(request["quantity"]),
                        unit_price=unit_price,
                        currency=str(row.get("currency") or "USD"),
                        source_type="document",
                        source_ref=f"document_id={doc.id}",
                        evidence=f"filename={doc.filename}, sku={row_sku}",
                    )

            text = str(data.get("text", ""))
            tokens = self._extract_search_tokens(message=sku)
            extracted = self._try_extract_price_from_text(text, sku_hint=sku, tokens=tokens)
            if not extracted:
                continue

            unit_price = Decimal(extracted["unit_price"])
            return self._build_pricing_line(
                sku=sku,
                name=sku,
                quantity=Decimal(request["quantity"]),
                unit_price=unit_price,
                currency=extracted["currency"],
                source_type="document",
                source_ref=f"document_id={doc.id}",
                evidence=f"filename={doc.filename}, snippet={extracted['snippet']}",
            )

        return None

    def _document_line_for_label_request(self, db: Session, project_id: int, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        label = str(request.get("label") or "").strip()
        if not label:
            return None

        docs = (
            db.query(Document)
            .filter(Document.project_id == project_id)
            .filter(Document.parse_status == "completed")
            .order_by(Document.uploaded_at.desc())
            .all()
        )

        label_lower = label.lower()
        label_compact = re.sub(r"[^a-z0-9]", "", label_lower)

        for doc in docs:
            data = doc.extracted_data if isinstance(doc.extracted_data, dict) else {}

            pricing_items = data.get("pricing_items")
            if isinstance(pricing_items, list):
                for row in pricing_items:
                    if not isinstance(row, dict):
                        continue

                    row_sku = str(row.get("sku") or "").strip()
                    row_name = str(row.get("name") or "").strip()
                    row_sku_lower = row_sku.lower()
                    row_name_lower = row_name.lower()
                    row_name_compact = re.sub(r"[^a-z0-9]", "", row_name_lower)

                    is_match = (
                        (row_sku_lower and row_sku_lower == label_lower)
                        or (row_name_lower and row_name_lower == label_lower)
                        or (
                            label_compact
                            and len(label_compact) >= 8
                            and row_name_compact
                            and (label_compact in row_name_compact or row_name_compact in label_compact)
                        )
                    )
                    if not is_match:
                        continue

                    value = row.get("price") or row.get("unit_price")
                    if value is None:
                        continue

                    try:
                        unit_price = Decimal(str(value))
                    except InvalidOperation:
                        continue

                    if unit_price <= 0:
                        continue

                    return self._build_pricing_line(
                        sku=row_sku or None,
                        name=row_name or label,
                        quantity=Decimal(request["quantity"]),
                        unit_price=unit_price,
                        currency=str(row.get("currency") or "USD"),
                        source_type="document",
                        source_ref=f"document_id={doc.id}",
                        evidence=f"filename={doc.filename}, matched_label={label}",
                    )

            text = str(data.get("text", ""))
            tokens = self._extract_search_tokens(message=label)
            extracted = self._try_extract_price_from_text(text, sku_hint=label, tokens=tokens)
            if not extracted:
                continue

            unit_price = Decimal(extracted["unit_price"])
            return self._build_pricing_line(
                sku=None,
                name=label,
                quantity=Decimal(request["quantity"]),
                unit_price=unit_price,
                currency=extracted["currency"],
                source_type="document",
                source_ref=f"document_id={doc.id}",
                evidence=f"filename={doc.filename}, snippet={extracted['snippet']}",
            )

        return None

    def _synthesize_pricing_agent_response(
        self,
        *,
        lines: List[Dict[str, Any]],
        unresolved_skus: List[str],
        unresolved_non_sku_requests: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        unresolved_non_sku_requests = unresolved_non_sku_requests or []
        if not lines:
            return {
                "response": (
                    "I could not find pricing in the catalog or uploaded file extracts for this request. "
                    "Please provide an exact SKU or upload a file containing the unit price table."
                ),
                "sources": [],
                "fallback_used": True,
                "confidence": "low",
            }

        totals_by_currency: Dict[str, Decimal] = {}
        sources: List[Dict[str, str]] = []
        response_lines: List[str] = ["Grounded pricing calculation summary:"]

        for idx, line in enumerate(lines, start=1):
            currency = line["currency"]
            totals_by_currency[currency] = totals_by_currency.get(currency, Decimal("0")) + Decimal(line["line_total"])
            unit_price_display = self._format_money_m(Decimal(line["unit_price"]))
            line_total_display = self._format_money_m(Decimal(line["line_total"]))
            response_lines.append(
                f"{idx}) {line['name']} ({line['sku'] or 'no-sku'}): "
                f"{line['quantity_str']} * {unit_price_display} = {line_total_display} {currency} "
                f"[{line['source_type']}]"
            )
            sources.append(
                {
                    "source_type": line["source_type"],
                    "source_ref": line["source_ref"],
                    "evidence_snippet": line["evidence"],
                }
            )

        if len(totals_by_currency) == 1:
            currency = next(iter(totals_by_currency.keys()))
            total_display = self._format_money_m(totals_by_currency[currency])
            total_value = self._format_decimal(totals_by_currency[currency])
            response_lines.append(f"Grand total: {total_display} {currency}")
            summary_currency = currency
            summary_total = total_value
        else:
            summary_total_display = ", ".join(
                f"{self._format_money_m(amount)} {currency}"
                for currency, amount in sorted(totals_by_currency.items())
            )
            summary_total = ", ".join(
                f"{self._format_decimal(amount)} {currency}"
                for currency, amount in sorted(totals_by_currency.items())
            )
            response_lines.append(f"Grand total by currency: {summary_total_display}")
            summary_currency = "MULTI"

        if unresolved_skus:
            response_lines.append(
                "Unresolved SKU(s): " + ", ".join(unresolved_skus)
                + ". I did not estimate these values to avoid hallucination."
            )

        if unresolved_non_sku_requests:
            response_lines.append("Unresolved non-SKU request(s):")
            for entry in unresolved_non_sku_requests:
                response_lines.append(
                    f"- {entry['quantity_str']} * {entry['label']}: "
                    "catalog check = no exact SKU match; "
                    "uploaded document check = no extracted unit price match; "
                    "other-source estimation = skipped to avoid hallucination."
                )

        used_document = any(line["source_type"] == "document" for line in lines)
        fully_resolved = len(unresolved_skus) == 0 and len(unresolved_non_sku_requests) == 0
        if used_document and fully_resolved:
            confidence = "medium"
        elif not used_document and fully_resolved:
            confidence = "high"
        else:
            confidence = "low"

        fallback_used = used_document or bool(unresolved_skus) or bool(unresolved_non_sku_requests)

        return {
            "response": "\n".join(response_lines),
            "pricing_result": {
                "sku": None,
                "matched_item": f"{len(lines)} item(s)",
                "quantity": None,
                "unit_price": None,
                "currency": summary_currency,
                "total_price": summary_total,
                "formula": " + ".join(
                    f"{line['line_total_str']} {line['currency']}" for line in lines
                ),
            },
            "sources": sources,
            "fallback_used": fallback_used,
            "confidence": confidence,
        }

    async def _call_skill_for_estimation(
        self,
        *,
        project_id: int,
        user_id: int,
        message: str,
        registry: Dict[str, str],
        db: Optional[Session],
        trace: List[str],
    ) -> Optional[Dict[str, Any]]:
        """Try cost-specialist skills as tier-2 fallback for pricing queries.

        Tries aws-cost-expert first, then cloud-pricing, then any remaining skill.
        Returns the skill response if successful, None if all skills fail or are absent.
        """
        preferred = ["aws-cost-expert", "cloud-pricing"]
        # For multi-cloud queries prefer cloud-pricing
        lowered_msg = (message or "").lower()
        if any(p in lowered_msg for p in ("azure", "gcp", "google cloud", "multi-cloud", "compare", "vs azure", "vs gcp")):
            preferred = ["cloud-pricing", "aws-cost-expert"]
        candidates = [a for a in preferred if a in registry]
        # Append any other skills not already tried
        for alias in sorted(registry.keys()):
            if alias not in candidates:
                candidates.append(alias)

        for alias in candidates:
            trace.append(f"skill_fallback:attempt:{alias}")
            try:
                module_path = registry[alias]
                module = __import__(module_path, fromlist=["*"])
                if not hasattr(module, "chat") or not callable(module.chat):
                    continue

                chat_fn = getattr(module, "chat")
                signature = inspect.signature(chat_fn)
                params = signature.parameters
                if "db" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
                    result = chat_fn(project_id, user_id, message, db=db)
                else:
                    result = chat_fn(project_id, user_id, message)

                if inspect.isawaitable(result):
                    result = await result

                if isinstance(result, dict):
                    response_text = str(result.get("response") or "").strip()
                else:
                    response_text = str(result).strip()

                if not response_text:
                    trace.append(f"skill_fallback:empty_response:{alias}")
                    continue

                trace.append(f"skill_fallback:hit:{alias}")
                payload = result if isinstance(result, dict) else {"response": response_text}
                payload["skill_invoked"] = True
                payload["skill_alias"] = alias
                payload["skill_module"] = module_path
                payload.setdefault("fallback_used", True)
                payload.setdefault("confidence", "medium")
                return payload

            except Exception as exc:
                trace.append(f"skill_fallback:error:{alias}:{exc}")
                continue

        trace.append("skill_fallback:all_failed")
        return None

    def _llm_knowledge_base_estimation(
        self,
        *,
        project_id: int,
        user_id: int,
        message: str,
        trace: List[str],
    ) -> Dict[str, Any]:
        """Tier-3 fallback: LLM provides high-level estimation from its own knowledge base."""
        trace.append("llm_kb_estimation:attempt")
        prompt = (
            "You are an enterprise pricing consultant with broad knowledge of technology product costs.\n"
            "The user is asking a cost estimation question. No SKU catalog match was found and no specialist skill\n"
            "could provide exact figures. Provide a high-level estimation based on your knowledge.\n"
            "Rules:\n"
            "1) Clearly state this is an AI-based estimate, not a catalog price.\n"
            "2) Give reasonable ballpark ranges with the key assumptions stated.\n"
            "3) List what additional information would sharpen the estimate.\n"
            "4) If the question is about bank card issuance / RFP / payment systems, apply domain knowledge.\n"
            "5) Be concise and structured.\n"
            f"User question: {message}"
        )

        text = self._invoke_llm_prompt(prompt, think=False)
        if text:
            trace.append("llm_kb_estimation:success")
            return {
                "response": f"[AI Estimation — knowledge base only, not from catalog]\n\n{text}",
                "project_id": project_id,
                "user_id": user_id,
                "fallback_used": True,
                "confidence": "low",
                "llm_used": True,
                "llm_provider": self._effective_llm_provider() or "unknown",
                "estimation_source": "llm_knowledge_base",
            }

        trace.append("llm_kb_estimation:llm_unavailable")
        return {
            "response": (
                "I could not find pricing in the catalog or uploaded documents, "
                "and the specialist skills and AI estimation are currently unavailable. "
                "Please provide an exact SKU or upload a file containing the unit price table."
            ),
            "project_id": project_id,
            "user_id": user_id,
            "sources": [],
            "fallback_used": True,
            "confidence": "low",
        }

    async def _run_pricing_agent(
        self,
        *,
        db: Session,
        project_id: int,
        user_id: int,
        message: str,
        trace: List[str],
        registry: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        registry = registry or {}
        default_quantity = self._extract_quantity(message)
        trace.append(
            f"planner:default_quantity:{self._format_decimal(default_quantity, places=0) if default_quantity == default_quantity.to_integral_value() else self._format_decimal(default_quantity)}"
        )

        requested_items = self._extract_requested_items(message, default_quantity)
        unresolved_non_sku_requests: List[Dict[str, Any]] = []
        if self._llm_agent_enabled():
            trace.append("planner:llm:attempt")
            llm_actions = self._llm_plan_pricing_actions(
                db=db,
                message=message,
                default_quantity=default_quantity,
            )
            if llm_actions:
                requested_items = llm_actions
                trace.append(f"planner:llm:actions={len(llm_actions)}")
            else:
                trace.append("planner:llm:fallback_to_deterministic")

        if requested_items:
            unresolved_non_sku_requests = self._extract_non_sku_quantified_requests(
                message,
                [str(item.get("sku") or "") for item in requested_items],
            )
            if unresolved_non_sku_requests:
                trace.append(f"planner:unresolved_non_sku_quantified={len(unresolved_non_sku_requests)}")

        if not requested_items:
            trace.append("planner:no_explicit_sku_items")

            quantified_requests = self._extract_non_sku_quantified_requests(message, known_skus=[])
            if len(quantified_requests) >= 2:
                trace.append(f"planner:quantified_items:{len(quantified_requests)}")

                resolved_lines: List[Dict[str, Any]] = []
                unresolved_non_sku_requests = []

                trace.append("tool:catalog_lookup:start")
                unresolved_after_catalog: List[Dict[str, Any]] = []
                for request in quantified_requests:
                    catalog_line = self._catalog_line_for_label_request(db, request)
                    if catalog_line:
                        resolved_lines.append(catalog_line)
                    else:
                        unresolved_after_catalog.append(request)
                trace.append(f"tool:catalog_lookup:resolved={len(resolved_lines)}")

                if unresolved_after_catalog:
                    trace.append("tool:document_lookup:start")
                    for request in unresolved_after_catalog:
                        document_line = self._document_line_for_label_request(db, project_id, request)
                        if document_line:
                            resolved_lines.append(document_line)
                        else:
                            unresolved_non_sku_requests.append(request)
                    trace.append(f"tool:document_lookup:resolved={len(resolved_lines)}")
                    trace.append(f"tool:document_lookup:unresolved_non_sku={len(unresolved_non_sku_requests)}")

                if resolved_lines:
                    return self._synthesize_pricing_agent_response(
                        lines=resolved_lines,
                        unresolved_skus=[],
                        unresolved_non_sku_requests=unresolved_non_sku_requests,
                    )

                # Tier-2: no grounded match — try specialist skills
                trace.append("pricing_response:no_grounded_match:tier2_skill_attempt")
                skill_result = await self._call_skill_for_estimation(
                    project_id=project_id,
                    user_id=user_id,
                    message=message,
                    registry=registry,
                    db=db,
                    trace=trace,
                )
                if skill_result:
                    return skill_result

                # Tier-3: LLM knowledge-base estimation
                return self._llm_knowledge_base_estimation(
                    project_id=project_id,
                    user_id=user_id,
                    message=message,
                    trace=trace,
                )

            # Tier-1: catalog lookup
            catalog_result = self._lookup_catalog_pricing(db, message, default_quantity)
            if catalog_result:
                trace.append("catalog_lookup:hit")
                return catalog_result

            trace.append("catalog_lookup:miss")

            # Tier-1b: document lookup
            doc_result = self._lookup_document_pricing(db, project_id, message, default_quantity)
            if doc_result:
                trace.append("document_lookup:hit")
                return doc_result

            trace.append("document_lookup:miss")

            # Tier-2: specialist skills
            trace.append("pricing_response:no_grounded_match:tier2_skill_attempt")
            skill_result = await self._call_skill_for_estimation(
                project_id=project_id,
                user_id=user_id,
                message=message,
                registry=registry,
                db=db,
                trace=trace,
            )
            if skill_result:
                return skill_result

            # Tier-3: LLM knowledge-base estimation
            return self._llm_knowledge_base_estimation(
                project_id=project_id,
                user_id=user_id,
                message=message,
                trace=trace,
            )

        trace.append(f"planner:explicit_items:{len(requested_items)}")

        resolved_lines: List[Dict[str, Any]] = []
        unresolved_requests: List[Dict[str, Any]] = []

        trace.append("tool:catalog_lookup:start")
        for request in requested_items:
            catalog_line = self._catalog_line_for_request(db, request)
            if catalog_line:
                resolved_lines.append(catalog_line)
            else:
                unresolved_requests.append(request)
        trace.append(f"tool:catalog_lookup:resolved={len(resolved_lines)}")

        unresolved_skus: List[str] = []
        if unresolved_requests:
            trace.append("tool:document_lookup:start")
            still_unresolved: List[Dict[str, Any]] = []
            for request in unresolved_requests:
                document_line = self._document_line_for_request(db, project_id, request)
                if document_line:
                    resolved_lines.append(document_line)
                else:
                    still_unresolved.append(request)
            unresolved_skus = [str(req.get("sku") or "").strip() for req in still_unresolved if str(req.get("sku") or "").strip()]
            trace.append(f"tool:document_lookup:resolved={len(resolved_lines)}")
            trace.append(f"tool:document_lookup:unresolved={len(unresolved_skus)}")

        if resolved_lines:
            return self._synthesize_pricing_agent_response(
                lines=resolved_lines,
                unresolved_skus=unresolved_skus,
                unresolved_non_sku_requests=unresolved_non_sku_requests,
            )

        # Tier-2: no grounded catalog/doc match — try specialist skills
        trace.append("pricing_response:no_grounded_match:tier2_skill_attempt")
        skill_result = await self._call_skill_for_estimation(
            project_id=project_id,
            user_id=user_id,
            message=message,
            registry=registry,
            db=db,
            trace=trace,
        )
        if skill_result:
            return skill_result

        # Tier-3: LLM knowledge-base estimation
        return self._llm_knowledge_base_estimation(
            project_id=project_id,
            user_id=user_id,
            message=message,
            trace=trace,
        )

    def _build_catalog_response(self, item: PricingItem, quantity: Decimal) -> Dict[str, Any]:
        unit_price = Decimal(item.price)
        total = unit_price * quantity
        quantity_str = self._format_decimal(quantity, places=0) if quantity == quantity.to_integral_value() else self._format_decimal(quantity)
        unit_price_str = self._format_decimal(unit_price)
        total_str = self._format_decimal(total)

        category_name = None
        try:
            if item.category is not None:
                category_name = item.category.name
        except Exception:
            category_name = None

        response_text = (
            f"Catalog price found for {item.name} ({item.sku or 'no-sku'}).\n"
            f"Unit price: {unit_price_str} {item.currency} per {item.unit}.\n"
            f"Quantity: {quantity_str}.\n"
            f"Total price: {quantity_str} * {unit_price_str} = {total_str} {item.currency}.\n"
            f"Source: Pricing Catalog | SKU: {item.sku or 'N/A'} | Item ID: {item.id}"
            f" | Category: {category_name or 'N/A'} | Effective date: {item.effective_date}"
        )

        return {
            "response": response_text,
            "pricing_result": {
                "sku": item.sku,
                "matched_item": item.name,
                "quantity": quantity_str,
                "unit_price": unit_price_str,
                "currency": item.currency,
                "total_price": total_str,
                "formula": f"{quantity_str} * {unit_price_str} = {total_str}",
            },
            "sources": [
                {
                    "source_type": "catalog",
                    "source_ref": f"pricing_item_id={item.id}",
                    "evidence_snippet": (
                        f"SKU={item.sku or 'N/A'}, category={category_name or 'N/A'}, "
                        f"effective_date={item.effective_date}"
                    ),
                }
            ],
            "fallback_used": False,
            "confidence": "high",
        }

    def _lookup_catalog_pricing(
        self,
        db: Session,
        message: str,
        quantity: Decimal,
    ) -> Optional[Dict[str, Any]]:
        sku_hint = self._extract_sku_hint(message)
        sku_mentions = self._extract_sku_mentions(message)
        tokens = self._extract_search_tokens(message)

        candidates = db.query(PricingItem).filter(PricingItem.is_active.is_(True)).all()
        if not candidates:
            return None

        candidate_by_sku: Dict[str, PricingItem] = {}
        for item in candidates:
            sku = (item.sku or "").strip()
            if not sku:
                continue
            candidate_by_sku.setdefault(sku.lower(), item)

        selected_items: List[PricingItem] = []
        for mention in sku_mentions:
            item = candidate_by_sku.get(mention.lower())
            if item is None:
                continue
            if any(existing.id == item.id for existing in selected_items):
                continue
            selected_items.append(item)

        if len(selected_items) == 1:
            per_sku_qty = self._extract_quantity_for_sku(message, selected_items[0].sku or "", quantity)
            return self._build_catalog_response(selected_items[0], per_sku_qty)

        if len(selected_items) > 1:
            line_payloads: List[Dict[str, Any]] = []
            sources: List[Dict[str, Any]] = []
            totals_by_currency: Dict[str, Decimal] = {}

            for idx, item in enumerate(selected_items, start=1):
                sku_value = item.sku or ""
                item_quantity = self._extract_quantity_for_sku(message, sku_value, Decimal("1"))
                unit_price = Decimal(item.price)
                line_total = unit_price * item_quantity
                currency = (item.currency or "USD").upper()
                totals_by_currency[currency] = totals_by_currency.get(currency, Decimal("0")) + line_total

                quantity_str = (
                    self._format_decimal(item_quantity, places=0)
                    if item_quantity == item_quantity.to_integral_value()
                    else self._format_decimal(item_quantity)
                )
                unit_price_str = self._format_decimal(unit_price)
                line_total_str = self._format_decimal(line_total)

                line_payloads.append(
                    {
                        "sku": sku_value or None,
                        "name": item.name,
                        "quantity": quantity_str,
                        "unit_price": unit_price_str,
                        "currency": currency,
                        "line_total": line_total_str,
                        "formula": f"{quantity_str} * {unit_price_str} = {line_total_str}",
                    }
                )

                sources.append(
                    {
                        "source_type": "catalog",
                        "source_ref": f"pricing_item_id={item.id}",
                        "evidence_snippet": f"SKU={sku_value or 'N/A'}, name={item.name}",
                    }
                )

            response_lines = ["Catalog pricing calculation summary:"]
            for idx, line in enumerate(line_payloads, start=1):
                response_lines.append(
                    f"{idx}) {line['name']} ({line['sku'] or 'no-sku'}): "
                    f"{line['quantity']} * {line['unit_price']} = {line['line_total']} {line['currency']}"
                )

            if len(totals_by_currency) == 1:
                only_currency = next(iter(totals_by_currency.keys()))
                grand_total = self._format_decimal(totals_by_currency[only_currency])
                response_lines.append(f"Grand total: {grand_total} {only_currency}")
                pricing_result = {
                    "sku": None,
                    "matched_item": f"{len(line_payloads)} catalog items",
                    "quantity": None,
                    "unit_price": None,
                    "currency": only_currency,
                    "total_price": grand_total,
                    "formula": " + ".join(
                        f"{line['line_total']} {line['currency']}" for line in line_payloads
                    ),
                }
            else:
                totals_text = ", ".join(
                    f"{self._format_decimal(amount)} {currency}"
                    for currency, amount in sorted(totals_by_currency.items())
                )
                response_lines.append(f"Grand total by currency: {totals_text}")
                pricing_result = {
                    "sku": None,
                    "matched_item": f"{len(line_payloads)} catalog items",
                    "quantity": None,
                    "unit_price": None,
                    "currency": "MULTI",
                    "total_price": totals_text,
                    "formula": " + ".join(
                        f"{line['line_total']} {line['currency']}" for line in line_payloads
                    ),
                }

            response_lines.append("Source: Pricing Catalog")
            return {
                "response": "\n".join(response_lines),
                "pricing_result": pricing_result,
                "sources": sources,
                "fallback_used": False,
                "confidence": "high",
            }

        if sku_hint:
            exact = candidate_by_sku.get(sku_hint.lower())
            if exact:
                return self._build_catalog_response(exact, quantity)

        best_item = None
        best_score = 0

        for item in candidates:
            score = self._score_pricing_item(item, sku_hint=sku_hint, tokens=tokens)
            if score > best_score:
                best_score = score
                best_item = item

        if best_item is None or best_score <= 0:
            return None

        return self._build_catalog_response(best_item, quantity)

    def _try_extract_price_from_text(self, text: str, sku_hint: Optional[str], tokens: List[str]) -> Optional[Dict[str, str]]:
        if not text:
            return None

        lines = []
        for raw_line in text.splitlines():
            line = self._sanitize_text_line(raw_line)
            if not line:
                continue
            if not self._is_human_readable_line(line):
                continue
            lines.append(line)

        price_patterns = [
            re.compile(r"\b(USD|SGD|EUR|HKD)\b\s*([0-9][0-9,]*(?:\.[0-9]+)?)", flags=re.IGNORECASE),
            re.compile(r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)", flags=re.IGNORECASE),
            re.compile(r"(?:unit\s+price|price|cost)\D{0,12}([0-9][0-9,]*(?:\.[0-9]+)?)", flags=re.IGNORECASE),
        ]

        for line in lines:
            lower_line = line.lower()
            if sku_hint and sku_hint.lower() not in lower_line:
                if not any(token in lower_line for token in tokens[:5]):
                    continue
            elif tokens and not any(token in lower_line for token in tokens[:5]):
                continue

            for idx, pattern in enumerate(price_patterns):
                match = pattern.search(line)
                if not match:
                    continue

                if idx == 0:
                    currency = (match.group(1) or "USD").upper()
                    amount_raw = match.group(2)
                else:
                    currency = "USD"
                    amount_raw = match.group(1)

                try:
                    amount = Decimal(amount_raw.replace(",", ""))
                except InvalidOperation:
                    continue

                if amount <= 0:
                    continue

                return {
                    "currency": currency,
                    "unit_price": str(amount),
                    "snippet": self._sanitize_text_line(line)[:220],
                }

        return None

    def _lookup_document_pricing(
        self,
        db: Session,
        project_id: int,
        message: str,
        quantity: Decimal,
    ) -> Optional[Dict[str, Any]]:
        sku_hint = self._extract_sku_hint(message)
        tokens = self._extract_search_tokens(message)

        docs = (
            db.query(Document)
            .filter(Document.project_id == project_id)
            .filter(Document.parse_status == "completed")
            .order_by(Document.uploaded_at.desc())
            .all()
        )

        for doc in docs:
            data = doc.extracted_data if isinstance(doc.extracted_data, dict) else {}

            pricing_items = data.get("pricing_items")
            if isinstance(pricing_items, list):
                for row in pricing_items:
                    if not isinstance(row, dict):
                        continue
                    sku = str(row.get("sku", "")).strip()
                    name = str(row.get("name", "")).strip()
                    searchable = f"{sku} {name}".lower()
                    if sku_hint and sku_hint.lower() not in searchable:
                        continue
                    if not sku_hint and tokens and not any(token in searchable for token in tokens[:5]):
                        continue

                    value = row.get("price") or row.get("unit_price")
                    if value is None:
                        continue

                    try:
                        unit_price = Decimal(str(value))
                    except InvalidOperation:
                        continue

                    if unit_price <= 0:
                        continue

                    currency = str(row.get("currency") or "USD").upper()
                    quantity_str = self._format_decimal(quantity, places=0) if quantity == quantity.to_integral_value() else self._format_decimal(quantity)
                    unit_price_str = self._format_decimal(unit_price)
                    total = self._format_decimal(unit_price * quantity)
                    matched_name = name or sku or "requested resource"
                    return {
                        "response": (
                            f"Catalog pricing was not found. I used uploaded document pricing for {matched_name}.\n"
                            f"Unit price: {unit_price_str} {currency}.\n"
                            f"Quantity: {quantity_str}.\n"
                            f"Total price: {quantity_str} * {unit_price_str} = {total} {currency}.\n"
                            f"Source: Uploaded document | Document ID: {doc.id} | Filename: {doc.filename}"
                        ),
                        "pricing_result": {
                            "sku": sku or None,
                            "matched_item": matched_name,
                            "quantity": quantity_str,
                            "unit_price": unit_price_str,
                            "currency": currency,
                            "total_price": total,
                            "formula": f"{quantity_str} * {unit_price_str} = {total}",
                        },
                        "sources": [
                            {
                                "source_type": "document",
                                "source_ref": f"document_id={doc.id}",
                                "evidence_snippet": f"filename={doc.filename}",
                            }
                        ],
                        "fallback_used": True,
                        "confidence": "medium",
                    }

            text = str(data.get("text", ""))
            match = self._try_extract_price_from_text(text, sku_hint=sku_hint, tokens=tokens)
            if not match:
                continue

            unit_price = Decimal(match["unit_price"])
            quantity_str = self._format_decimal(quantity, places=0) if quantity == quantity.to_integral_value() else self._format_decimal(quantity)
            unit_price_str = self._format_decimal(unit_price)
            total = self._format_decimal(unit_price * quantity)

            return {
                "response": (
                    "Catalog pricing was not found. I used uploaded file extracted information.\n"
                    f"Unit price: {unit_price_str} {match['currency']}.\n"
                    f"Quantity: {quantity_str}.\n"
                    f"Total price: {quantity_str} * {unit_price_str} = {total} {match['currency']}.\n"
                    f"Source: Uploaded document | Document ID: {doc.id} | Filename: {doc.filename}"
                    f" | Evidence: {match['snippet']}"
                ),
                "pricing_result": {
                    "sku": sku_hint,
                    "matched_item": "uploaded document extracted pricing",
                    "quantity": quantity_str,
                    "unit_price": unit_price_str,
                    "currency": match["currency"],
                    "total_price": total,
                    "formula": f"{quantity_str} * {unit_price_str} = {total}",
                },
                "sources": [
                    {
                        "source_type": "document",
                        "source_ref": f"document_id={doc.id}",
                        "evidence_snippet": match["snippet"],
                    }
                ],
                "fallback_used": True,
                "confidence": "medium",
            }

        return None

    def _pricing_response(
        self,
        project_id: int,
        message: str,
        db: Optional[Session],
    ) -> Optional[Dict[str, Any]]:
        if db is None or not self._is_pricing_question(message):
            return None

        quantity = self._extract_quantity(message)

        catalog_result = self._lookup_catalog_pricing(db, message, quantity)
        if catalog_result:
            return catalog_result

        doc_result = self._lookup_document_pricing(db, project_id, message, quantity)
        if doc_result:
            return doc_result

        return {
            "response": (
                "I could not find pricing in the catalog or uploaded file extracts for this request. "
                "Please provide an exact SKU or upload a file containing the unit price table."
            ),
            "sources": [],
            "fallback_used": True,
            "confidence": "low",
        }

    def _invoke_skill_by_alias(
        self,
        *,
        alias: str,
        module_path: str,
        project_id: int,
        user_id: int,
        message: str,
        db: Optional[Session] = None,
    ) -> Any:
        """Directly invoke a skill module by its resolved alias and module path.

        Unlike _call_local_skill, this bypasses message parsing and goes straight
        to the module's chat() function with the clean user message.
        """
        try:
            module = __import__(module_path, fromlist=["*"])
        except ImportError as exc:
            raise NotImplementedError(f"couldn't import skill {module_path}: {exc}")

        if not hasattr(module, "chat") or not callable(module.chat):
            raise NotImplementedError(f"skill {module_path} has no callable chat()")

        chat_fn = getattr(module, "chat")
        sig = inspect.signature(chat_fn)
        params = sig.parameters
        if "db" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return chat_fn(project_id, user_id, message, db=db)
        return chat_fn(project_id, user_id, message)

    def _call_local_skill(
        self,
        project_id: int,
        user_id: int,
        message: str,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        requested_alias, routed_message = self._extract_skill_alias(message)
        skill_registry = self._parse_local_skill_registry()

        skill_path: Optional[str] = None
        if requested_alias:
            skill_path = skill_registry.get(requested_alias)
            if not skill_path:
                available = sorted(skill_registry.keys())
                available_text = ", ".join(available) if available else "none"
                return {
                    "response": (
                        f"Local skill '{requested_alias}' is not configured. "
                        f"Available skills: {available_text}."
                    ),
                    "project_id": project_id,
                    "user_id": user_id,
                    "fallback_used": True,
                    "confidence": "low",
                }
        else:
            skill_path = str(self._runtime_value("CHAT_LOCAL_SKILL", "")).strip() or None
            if not skill_path:
                if len(skill_registry) == 1:
                    skill_path = next(iter(skill_registry.values()))
                elif len(skill_registry) > 1:
                    aliases = ", ".join(sorted(skill_registry.keys()))
                    return {
                        "response": (
                            "Multiple local skills are configured. "
                            f"Please specify one using '/skill <alias> <message>'. Available: {aliases}."
                        ),
                        "project_id": project_id,
                        "user_id": user_id,
                        "fallback_used": True,
                        "confidence": "low",
                    }

        if not skill_path:
            raise NotImplementedError("no local chat skill configured")

        try:
            module = __import__(skill_path, fromlist=["*"])
        except ImportError as exc:
            raise NotImplementedError(f"couldn't import chat skill {skill_path}: {exc}")

        if not hasattr(module, "chat") or not callable(module.chat):
            raise NotImplementedError(f"chat skill {skill_path} has no callable chat()")

        chat_fn = getattr(module, "chat")
        signature = inspect.signature(chat_fn)
        params = signature.parameters
        if "db" in params or any(param.kind == inspect.Parameter.VAR_KEYWORD for param in params.values()):
            return chat_fn(project_id, user_id, routed_message, db=db)
        return chat_fn(project_id, user_id, routed_message)

    def _parse_local_skill_registry(self) -> Dict[str, str]:
        discovered: Dict[str, str] = {}

        try:
            package = importlib.import_module("app.local_skills")
            package_paths = getattr(package, "__path__", None)
            if package_paths:
                for module_info in pkgutil.iter_modules(package_paths):
                    module_name = module_info.name
                    if not module_name.endswith("_skill"):
                        continue

                    module_path = f"app.local_skills.{module_name}"
                    alias = module_name[: -len("_skill")].replace("_", "-").strip().lower()
                    if alias:
                        discovered[alias] = module_path

                    try:
                        module = importlib.import_module(module_path)
                        explicit_alias = str(getattr(module, "SKILL_ALIAS", "") or "").strip().lower()
                        if explicit_alias:
                            discovered[explicit_alias] = module_path

                        explicit_aliases = getattr(module, "SKILL_ALIASES", None)
                        if isinstance(explicit_aliases, (list, tuple, set)):
                            for candidate in explicit_aliases:
                                alias_value = str(candidate or "").strip().lower()
                                if alias_value:
                                    discovered[alias_value] = module_path
                    except Exception:
                        continue
        except Exception:
            discovered = {}

        raw = str(self._runtime_value("CHAT_LOCAL_SKILLS", "")).strip()
        if not raw:
            return discovered

        registry: Dict[str, str] = dict(discovered)
        for entry in raw.split(","):
            token = entry.strip()
            if not token:
                continue

            if "=" in token or ":" in token:
                if "=" in token:
                    alias, module_path = token.split("=", 1)
                else:
                    alias, module_path = token.split(":", 1)
                alias = alias.strip().lower()
                module_path = module_path.strip()
            else:
                module_path = token
                alias = module_path.rsplit(".", 1)[-1].strip().lower()

            if not alias or not module_path:
                continue

            registry[alias] = module_path

        return registry

    def _skill_descriptions(self, registry: Dict[str, str]) -> Dict[str, str]:
        descriptions: Dict[str, str] = {}
        for alias, module_path in registry.items():
            summary = ""
            try:
                module = importlib.import_module(module_path)
                summary = str(getattr(module, "SKILL_DESCRIPTION", "") or "").strip()
                if not summary:
                    doc = str(getattr(module, "__doc__", "") or "").strip()
                    if doc:
                        summary = doc.splitlines()[0].strip()
            except Exception:
                summary = ""

            descriptions[alias] = summary
        return descriptions

    def _llm_route_skill_alias(self, message: str, registry: Dict[str, str]) -> Optional[str]:
        if not registry:
            return None

        descriptions = self._skill_descriptions(registry)
        candidate_lines = []
        for alias in sorted(registry.keys()):
            summary = descriptions.get(alias) or ""
            candidate_lines.append(f"- {alias}: {summary}")

        prompt = (
            "You are a skill router. Choose the SINGLE best skill alias for the user request.\n"
            "Return strict JSON only, no markdown, no explanation.\n"
            "Schema: {\"alias\": \"<alias>\"} or {\"alias\": null} when no skill fits.\n"
            "Only choose from the provided aliases.\n"
            "Available skills:\n"
            + "\n".join(candidate_lines)
            + "\n"
            + f"User request: {message}"
        )

        raw = self._invoke_llm_prompt(prompt, think=False)
        parsed = self._extract_json_object(raw or "")
        if not parsed:
            return None

        alias = str(parsed.get("alias") or "").strip().lower()
        if not alias:
            return None

        return alias if alias in registry else None

    def _llm_agent_decision(
        self,
        *,
        message: str,
        forced_skill_alias: Optional[str],
        registry: Dict[str, str],
    ) -> Optional[AgentDecision]:
        if not self._llm_agent_enabled():
            return None

        candidate_lines: List[str] = []
        descriptions = self._skill_descriptions(registry)
        for alias in sorted(registry.keys()):
            candidate_lines.append(f"- {alias}: {descriptions.get(alias) or ''}")

        prompt = (
            "You are a routing planner for an assistant agent in a bank card issuing RFP platform.\n"
            "Choose route from exactly one of: common, skill, sku.\n"
            "Rules:\n"
            "1) Use sku when the user references an explicit SKU code OR asks for a price of a specific catalog item (e.g. 'price of SKU-001', 'how much is CARD-PRE-001', 'cost of man-day', 'price per card').\n"
            "2) Use skill ONLY when the user asks specifically about cloud infrastructure costs (AWS/Azure/GCP/EC2/RDS/Lambda/VM/serverless/cloud storage) that require specialist cloud pricing knowledge.\n"
            "3) Use common for general Q&A, how-to, process questions, and anything not covered by rules 1-2.\n"
            "4) If forced_skill_alias is present, route must be skill and skill_alias must equal it.\n"
            "5) When routing to skill, pick the most relevant alias from available_skills. For AWS cost questions prefer aws-cost-expert. For multi-cloud prefer cloud-pricing.\n"
            "6) Do NOT route to skill for non-cloud pricing questions — use sku for catalog/item price lookups.\n"
            "Output strict JSON only:\n"
            "{\"route\":\"common|skill|sku\",\"skill_alias\":\"<alias-or-null>\",\"reason\":\"<short>\"}\n"
            f"forced_skill_alias={forced_skill_alias or 'null'}\n"
            "available_skills:\n"
            + "\n".join(candidate_lines)
            + "\n"
            + f"user_message={message}"
        )

        raw = self._invoke_llm_prompt(prompt, think=False)
        parsed = self._extract_json_object(raw or "")
        if not parsed:
            return None

        route = str(parsed.get("route") or "").strip().lower()
        if route not in {"common", "skill", "sku"}:
            return None

        reason = str(parsed.get("reason") or "llm_router").strip() or "llm_router"
        chosen_alias = str(parsed.get("skill_alias") or "").strip().lower() or None

        if forced_skill_alias:
            chosen_alias = forced_skill_alias
            route = "skill"

        if chosen_alias and chosen_alias not in registry:
            chosen_alias = None

        if route == "skill" and not chosen_alias:
            chosen_alias = self._llm_route_skill_alias(message, registry)

        if route == "skill" and not chosen_alias:
            return None

        return AgentDecision(
            route=route,  # type: ignore[arg-type]
            reason=reason,
            forced_skill_alias=forced_skill_alias,
            selected_skill_alias=chosen_alias,
        )

    def _heuristic_agent_decision(
        self,
        *,
        message: str,
        forced_skill_alias: Optional[str],
        registry: Dict[str, str],
    ) -> AgentDecision:
        if forced_skill_alias:
            return AgentDecision(
                route="skill",
                reason="forced_skill_alias",
                forced_skill_alias=forced_skill_alias,
                selected_skill_alias=forced_skill_alias if forced_skill_alias in registry else None,
            )

        # If the message explicitly mentions a SKU code (e.g. "SKU-001", "CARD-PRE-001"),
        # route to sku path for catalog lookup first.
        if self._extract_sku_mentions(message):
            return AgentDecision(route="sku", reason="explicit_sku_mention")

        # For cost estimation / cloud pricing questions without explicit SKUs,
        # try skill routing before falling back to raw catalog lookup.
        if self._is_pricing_question(message):
            # Prefer cost-specialist skills for cloud/infrastructure cost questions
            cloud_keywords = ("aws", "azure", "gcp", "google cloud", "ec2", "vm", "instance",
                              "cloud", "server", "compute", "rds", "lambda", "s3")
            is_cloud_cost = any(kw in message.lower() for kw in cloud_keywords)

            if is_cloud_cost:
                # Pick the best skill for the job
                # For multi-cloud comparisons prefer cloud-pricing; for AWS-only prefer aws-cost-expert
                lowered_msg = message.lower()
                multi_cloud_hint = any(p in lowered_msg for p in ("azure", "gcp", "google cloud", "compare", "vs azure", "vs gcp", "multi-cloud"))
                if multi_cloud_hint:
                    preferred_aliases = ["cloud-pricing", "aws-cost-expert"]
                else:
                    preferred_aliases = ["aws-cost-expert", "cloud-pricing"]
                for preferred in preferred_aliases:
                    if preferred in registry:
                        return AgentDecision(
                            route="skill",
                            reason="cloud_cost_estimation_skill",
                            selected_skill_alias=preferred,
                        )
                # Try LLM skill routing as fallback
                selected = self._llm_route_skill_alias(message, registry)
                if selected:
                    return AgentDecision(
                        route="skill",
                        reason="cloud_cost_llm_skill_selection",
                        selected_skill_alias=selected,
                    )

            # Non-cloud pricing question — try catalog (sku) route
            return AgentDecision(route="sku", reason="pricing_query_catalog_lookup")

        if self._is_skill_intent_hint(message):
            selected = self._llm_route_skill_alias(message, registry)
            if selected:
                return AgentDecision(
                    route="skill",
                    reason="skill_hint_detected",
                    selected_skill_alias=selected,
                )

        local_policy = self._effective_local_skill_policy(forced_skill=False)
        if local_policy == "ai_required" and not self._llm_agent_enabled():
            raw_multi_skills = str(self._runtime_value("CHAT_LOCAL_SKILLS", "")).strip()
            configured_aliases: List[str] = []
            if raw_multi_skills:
                for entry in raw_multi_skills.split(","):
                    chunk = entry.strip()
                    if not chunk:
                        continue
                    if "=" in chunk:
                        alias, _ = chunk.split("=", 1)
                        alias_value = alias.strip().lower()
                        if alias_value:
                            configured_aliases.append(alias_value)

            if len(configured_aliases) == 1 and configured_aliases[0] in registry:
                return AgentDecision(
                    route="skill",
                    reason="single_configured_skill_ai_required",
                    selected_skill_alias=configured_aliases[0],
                )

            if len(registry) == 1:
                single_alias = next(iter(registry.keys()))
                return AgentDecision(
                    route="skill",
                    reason="single_skill_ai_required",
                    selected_skill_alias=single_alias,
                )

        return AgentDecision(route="common", reason="default_common")

    def _build_agent_decision(
        self,
        *,
        message: str,
        forced_skill_alias: Optional[str],
        registry: Dict[str, str],
    ) -> AgentDecision:
        llm_decision = self._llm_agent_decision(
            message=message,
            forced_skill_alias=forced_skill_alias,
            registry=registry,
        )
        if llm_decision:
            return llm_decision

        return self._heuristic_agent_decision(
            message=message,
            forced_skill_alias=forced_skill_alias,
            registry=registry,
        )

    def _common_chat_response(
        self,
        *,
        project_id: int,
        user_id: int,
        message: str,
        db: Optional[Session],
    ) -> Dict[str, Any]:
        prompt = (
            "You are a concise enterprise assistant.\n"
            "Answer directly, avoid hallucinations, and ask one concise follow-up if missing critical info.\n"
            "If request needs SKU lookup or skill execution, say so explicitly.\n"
            f"user_message={message}"
        )

        text = self._invoke_llm_prompt(prompt, think=True)
        if text:
            return {
                "response": text,
                "project_id": project_id,
                "user_id": user_id,
                "fallback_used": False,
                "confidence": "medium",
                "llm_used": True,
                "llm_provider": self._effective_llm_provider() or "unknown",
            }

        fallback = self._fallback_response(project_id, user_id, message, db=db)
        fallback["fallback_used"] = True
        fallback["confidence"] = "low"
        fallback["llm_used"] = False
        fallback["fallback_reason"] = "llm_unavailable"
        return fallback

    def _extract_skill_alias(self, message: str) -> tuple[Optional[str], str]:
        stripped = message.strip()
        alias_match = re.match(r"^/skill\s+([A-Za-z0-9_.-]+)(?:\s+(.*))?$", stripped, flags=re.IGNORECASE)
        if not alias_match:
            return None, message

        alias = alias_match.group(1).strip().lower()
        routed_message = (alias_match.group(2) or "").strip()
        if not routed_message:
            routed_message = message

        return alias, routed_message

    def _fallback_response(
        self,
        project_id: int,
        user_id: int,
        message: str,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        base = "[fallback] Local LLM did not return a response. Please retry."

        if db is not None:
            try:
                latest_doc = (
                    db.query(Document)
                    .filter(Document.project_id == project_id)
                    .order_by(Document.uploaded_at.desc())
                    .first()
                )
                if latest_doc and isinstance(latest_doc.extracted_data, dict):
                    doc_text = str(latest_doc.extracted_data.get("text", "")).strip()
                    if doc_text and self._is_human_readable_line(doc_text[:220]):
                        safe_preview = self._sanitize_text_line(doc_text)[:200]
                        if safe_preview and not safe_preview.startswith("%PDF-"):
                            base += f"\nContext from latest document: {safe_preview}"
            except Exception:
                pass

        return {
            "response": base,
            "project_id": project_id,
            "user_id": user_id,
        }

    def _forced_skill_failure_response(
        self,
        *,
        project_id: int,
        user_id: int,
        alias: str,
        available_aliases: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        available = available_aliases or []
        available_text = ", ".join(sorted(available)) if available else "none"
        return {
            "response": (
                f"Local skill '{alias}' is not configured. "
                f"Available skills: {available_text}."
            ),
            "project_id": project_id,
            "user_id": user_id,
            "fallback_used": True,
            "confidence": "low",
        }

    async def chat(
        self,
        project_id: int,
        user_id: int,
        message: str,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        forced_skill_alias, routed_message = self._extract_skill_alias(message)
        skill_registry = self._parse_local_skill_registry()

        trace: List[str] = []
        chat_mode = str(self._runtime_value("CHAT_MODE", settings.CHAT_MODE)).strip()
        provider = self._effective_llm_provider()
        trace.append(f"chat_mode:{chat_mode}")
        trace.append(f"llm_provider_effective:{provider or 'unset'}")

        decision = self._build_agent_decision(
            message=routed_message,
            forced_skill_alias=forced_skill_alias,
            registry=skill_registry,
        )
        trace.append(f"agent_route:{decision.route}")
        trace.append(f"agent_route_reason:{decision.reason}")

        if decision.route == "sku" and db is not None:
            trace.append("agent:sku_orchestrator:start")
            pricing_result = await self._run_pricing_agent(
                db=db,
                project_id=project_id,
                user_id=user_id,
                message=routed_message,
                trace=trace,
                registry=skill_registry,
            )
            pricing_result["project_id"] = project_id
            pricing_result["user_id"] = user_id
            return self._attach_agent_metadata(
                pricing_result,
                mode="tool_orchestrated_pricing_agent",
                trace=trace,
            )

        if decision.route == "skill":
            alias = decision.selected_skill_alias or forced_skill_alias
            if not alias or alias not in skill_registry:
                trace.append("local_skill:alias_unavailable")
                return self._attach_agent_metadata(
                    self._forced_skill_failure_response(
                        project_id=project_id,
                        user_id=user_id,
                        alias=alias or "unknown",
                        available_aliases=list(skill_registry.keys()),
                    ),
                    mode="local_skill_agent",
                    trace=trace,
                )

            # Use routed_message (stripped of /skill prefix) as the skill payload.
            # When the alias was auto-selected by the LLM/heuristic (not explicitly
            # typed by the user), routed_message already contains the clean user query.
            # When it was forced via "/skill <alias> <msg>", routed_message is the
            # part after the alias.
            skill_input_message = routed_message
            trace.append(f"local_skill:selected_alias:{alias}")

            try:
                local_result = self._invoke_skill_by_alias(
                    alias=alias,
                    module_path=skill_registry[alias],
                    project_id=project_id,
                    user_id=user_id,
                    message=skill_input_message,
                    db=db,
                )
                if inspect.isawaitable(local_result):
                    local_result = await local_result

                if isinstance(local_result, dict):
                    payload = dict(local_result)
                else:
                    payload = {"response": str(local_result)}

                payload.setdefault("project_id", project_id)
                payload.setdefault("user_id", user_id)
                payload["skill_invoked"] = True
                payload["skill_alias"] = alias
                payload["skill_module"] = skill_registry.get(alias)

                local_skill_policy = self._effective_local_skill_policy(forced_skill=bool(forced_skill_alias))
                payload["execution_policy"] = local_skill_policy

                llm_used = False
                can_attempt_synthesis = local_skill_policy in {"ai_required", "ai_preferred"} and not bool(payload.get("fallback_used"))
                if can_attempt_synthesis and payload.get("response"):
                    trace.append("local_skill:llm_synthesis:attempt")
                    synthesized = self._synthesize_local_skill_response(
                        user_message=routed_message,
                        skill_alias=alias,
                        skill_module=skill_registry.get(alias) or "unknown",
                        skill_payload=payload,
                    )
                    if synthesized:
                        payload["response"] = synthesized
                        llm_used = True
                        trace.append("local_skill:llm_synthesis:success")
                    else:
                        trace.append("local_skill:llm_synthesis:unavailable")

                if local_skill_policy == "ai_required" and not llm_used:
                    trace.append("local_skill:ai_required:degraded_to_direct")
                    payload["execution_policy_effective"] = "direct_skill_output"

                payload["llm_used"] = llm_used
                if llm_used:
                    payload["llm_provider"] = provider or "unknown"

                return self._attach_agent_metadata(
                    payload,
                    mode="local_skill_agent",
                    trace=trace,
                )
            except Exception:
                trace.append("local_skill:error")
                return self._attach_agent_metadata(
                    self._forced_skill_failure_response(
                        project_id=project_id,
                        user_id=user_id,
                        alias=alias,
                    ),
                    mode="local_skill_agent",
                    trace=trace,
                )

        trace.append("agent:common_chat:start")
        common = self._common_chat_response(
            project_id=project_id,
            user_id=user_id,
            message=routed_message,
            db=db,
        )
        if not bool(common.get("llm_used")):
            trace.append("common_chat:llm_unavailable:fallback")
        return self._attach_agent_metadata(
            common,
            mode="llm_common_agent",
            trace=trace,
        )


chat_service = ChatService()
