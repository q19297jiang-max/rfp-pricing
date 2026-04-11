"""Simple local chat skill for testing skill routing."""

from typing import Any, Dict, Optional


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    return {
        "response": f"[echo-skill] {message}",
        "project_id": project_id,
        "user_id": user_id,
    }
