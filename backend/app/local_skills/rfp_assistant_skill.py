"""RFP-focused local skill for summary and requirement extraction."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


COMMON_RFP_TERMS = {
    "the",
    "and",
    "for",
    "with",
    "must",
    "shall",
    "proposal",
    "vendor",
    "requirement",
    "service",
    "support",
    "security",
    "pricing",
    "delivery",
    "project",
    "solution",
    "compliance",
    "contract",
}


def _document_text_candidates(db: Optional[Any], project_id: int, limit: int = 8) -> List[Dict[str, str]]:
    if db is None:
        return []

    try:
        from ..models import Document
    except Exception:
        return []

    documents = (
        db.query(Document)
        .filter(Document.project_id == project_id)
        .order_by(Document.uploaded_at.desc())
        .limit(limit)
        .all()
    )
    if not documents:
        return []

    candidates: List[Dict[str, str]] = []
    for document in documents:
        if not isinstance(document.extracted_data, dict):
            continue
        payload = document.extracted_data
        text_value = ""
        for key in ("text", "summary", "content"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                text_value = value
                break

        parse_error = payload.get("parse_error")
        if not isinstance(parse_error, str):
            parse_error = ""

        filename = getattr(document, "filename", "")
        if not isinstance(filename, str):
            filename = ""

        candidates.append(
            {
                "filename": filename.strip(),
                "text": text_value,
                "parse_error": parse_error.strip(),
            }
        )

    return candidates


def _sanitize_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _looks_like_human_text(text: str) -> bool:
    sample = (text or "")[:5000]
    if len(sample) < 80:
        return False

    visible_chars = [ch for ch in sample if not ch.isspace()]
    if not visible_chars:
        return False

    printable_ratio = sum(1 for ch in visible_chars if ch.isprintable()) / len(visible_chars)
    alpha_ratio = sum(1 for ch in visible_chars if ch.isalpha()) / len(visible_chars)
    word_count = len(re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", sample))
    words_lower = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", sample)]
    common_term_hits = sum(1 for w in words_lower if w in COMMON_RFP_TERMS)
    word_density = len(words_lower) / max(1, len(sample.split()))

    return (
        printable_ratio >= 0.93
        and alpha_ratio >= 0.38
        and word_count >= 16
        and word_density >= 0.55
        and common_term_hits >= 4
    )


def _clean_lines(text: str) -> List[str]:
    lines: List[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip(" -:\t")
        if len(cleaned) < 8:
            continue

        visible = [ch for ch in cleaned if not ch.isspace()]
        if not visible:
            continue

        safe_chars = sum(1 for ch in visible if (ch.isalnum() or ch in ".,;:!?()/%&-_'\""))
        safe_ratio = safe_chars / len(visible)
        alpha_words = re.findall(r"[A-Za-z]{3,}", cleaned)

        if safe_ratio < 0.78:
            continue
        if len(alpha_words) < 2:
            continue
        if len(set(alpha_words)) == 1 and len(alpha_words) >= 4:
            continue

        lines.append(cleaned)
    return lines


def _pick_requirements(lines: List[str], limit: int = 6) -> List[str]:
    keywords = (
        "must",
        "shall",
        "required",
        "requirement",
        "compliance",
        "security",
        "sla",
        "availability",
        "encryption",
        "authentication",
    )
    chosen: List[str] = []
    seen = set()
    for line in lines:
        lowered = line.lower()
        if not any(keyword in lowered for keyword in keywords):
            continue
        key = lowered[:120]
        if key in seen:
            continue
        seen.add(key)
        chosen.append(line)
        if len(chosen) >= limit:
            break
    return chosen


def _pick_risks(lines: List[str], limit: int = 5) -> List[str]:
    risk_patterns = (
        "without",
        "missing",
        "dependency",
        "penalty",
        "late",
        "delay",
        "unsupported",
        "not provided",
    )
    chosen: List[str] = []
    seen = set()
    for line in lines:
        lowered = line.lower()
        if not any(pattern in lowered for pattern in risk_patterns):
            continue
        key = lowered[:120]
        if key in seen:
            continue
        seen.add(key)
        chosen.append(line)
        if len(chosen) >= limit:
            break
    return chosen


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    candidate_payloads = _document_text_candidates(db, project_id)
    if not candidate_payloads:
        return {
            "response": (
                "[rfp-assistant] No parsed project document context is available yet. "
                "Upload and parse an RFP document first."
            ),
            "project_id": project_id,
            "user_id": user_id,
        }

    sanitized_candidates = []
    for item in candidate_payloads:
        sanitized_text = _sanitize_text(item.get("text", ""))
        sanitized_candidates.append(
            {
                "filename": item.get("filename", ""),
                "parse_error": item.get("parse_error", ""),
                "text": sanitized_text,
            }
        )

    text = next((item["text"] for item in sanitized_candidates if _looks_like_human_text(item["text"])), "")
    if not text:
        diagnostics: List[str] = []
        for item in sanitized_candidates[:3]:
            filename = item["filename"] or "(unknown file)"
            parse_error = item["parse_error"] or "no parse_error; extracted text empty/noisy"
            diagnostics.append(f"{filename}: {parse_error}")

        hint = ""
        if diagnostics:
            hint = " Recent files: " + " | ".join(diagnostics)

        return {
            "response": (
                "[rfp-assistant] Recent parsed documents look unreadable (likely binary/failed parsing). "
                "Please re-upload and parse a text-extractable RFP document, then try again."
                + hint
            ),
            "project_id": project_id,
            "user_id": user_id,
        }

    lines = _clean_lines(text)
    lower_message = (message or "").lower()

    if "risk" in lower_message:
        risk_lines = _pick_risks(lines)
        if not risk_lines:
            return {
                "response": "[rfp-assistant] No explicit risk statements were detected in the latest extracted text.",
                "project_id": project_id,
                "user_id": user_id,
            }
        return {
            "response": "[rfp-assistant] Potential risk signals:\n- " + "\n- ".join(risk_lines),
            "project_id": project_id,
            "user_id": user_id,
        }

    requirement_lines = _pick_requirements(lines)
    if requirement_lines:
        return {
            "response": "[rfp-assistant] Key requirements from the latest document:\n- " + "\n- ".join(requirement_lines),
            "project_id": project_id,
            "user_id": user_id,
        }

    if len(lines) < 3:
        return {
            "response": (
                "[rfp-assistant] The extracted document text quality is too low to identify requirements. "
                "Please re-parse the source file (prefer text-based PDF/DOCX over scanned/binary content)."
            ),
            "project_id": project_id,
            "user_id": user_id,
        }

    return {
        "response": "[rfp-assistant] Summary preview:\n" + "\n".join(lines[:5]),
        "project_id": project_id,
        "user_id": user_id,
    }
