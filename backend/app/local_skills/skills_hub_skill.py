"""Skills discovery local skill for downloaded SKILL.md modules."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _discover_skills_root() -> Optional[Path]:
    env_root = os.getenv("CHAT_SKILLS_ROOT", "").strip()
    if env_root:
        path = Path(env_root).expanduser().resolve()
        if path.exists() and path.is_dir():
            return path

    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "myskills"
        if candidate.exists() and candidate.is_dir():
            return candidate

    return None


def _parse_skill_file(skill_md: Path) -> Tuple[str, str]:
    text = skill_md.read_text(encoding="utf-8", errors="ignore")
    if text.startswith("---"):
        match = re.match(r"^---\n(.*?)\n---", text, flags=re.DOTALL)
        if match:
            frontmatter = match.group(1)
            name_match = re.search(r"^name:\s*['\"]?([^'\"\n]+)", frontmatter, flags=re.MULTILINE)
            desc_match = re.search(r"^description:\s*['\"]?([^'\"\n]+)", frontmatter, flags=re.MULTILINE)
            name = name_match.group(1).strip() if name_match else skill_md.parent.name
            description = desc_match.group(1).strip() if desc_match else ""
            return name, description

    return skill_md.parent.name, ""


def _query_tokens(message: str) -> List[str]:
    stopwords = {
        "find",
        "show",
        "skills",
        "skill",
        "for",
        "the",
        "and",
        "please",
        "list",
        "help",
        "with",
    }
    tokens = re.findall(r"[A-Za-z0-9_-]{2,}", message.lower())
    return [token for token in tokens if token not in stopwords]


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    skills_root = _discover_skills_root()
    if not skills_root:
        return {
            "response": "[skills-hub] Skills root not found. Set CHAT_SKILLS_ROOT to your downloaded skills directory.",
            "project_id": project_id,
            "user_id": user_id,
        }

    skill_files = sorted(skills_root.glob("*/SKILL.md"))
    if not skill_files:
        return {
            "response": f"[skills-hub] No SKILL.md files found under {skills_root}.",
            "project_id": project_id,
            "user_id": user_id,
        }

    tokens = _query_tokens(message or "")
    skills: List[Tuple[int, str, str]] = []
    for skill_file in skill_files:
        name, description = _parse_skill_file(skill_file)
        searchable = f"{name} {description}".lower()
        score = 0
        for token in tokens:
            if token in searchable:
                score += 2 if token in name.lower() else 1
        if not tokens:
            score = 1
        if score > 0:
            skills.append((score, name, description))

    if not skills:
        return {
            "response": "[skills-hub] No matching skills found for your query.",
            "project_id": project_id,
            "user_id": user_id,
        }

    skills.sort(key=lambda item: (-item[0], item[1]))
    lines = []
    for _, name, description in skills[:8]:
        desc = description or "No description"
        lines.append(f"{name}: {desc}")

    return {
        "response": "[skills-hub] Matching downloaded skills:\n- " + "\n- ".join(lines),
        "project_id": project_id,
        "user_id": user_id,
    }
