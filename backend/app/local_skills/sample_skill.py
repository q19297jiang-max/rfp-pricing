"""Sample local skill used for demo and testing.

Provides two simple callables:
- `parse(file_path: str) -> dict` — extracts raw text and simple metadata.
- `chat(project_id: int, user_id: int, message: str) -> dict` — returns a simple reply
  and includes text of the most recent document for the project when available.
"""
import asyncio
from pathlib import Path
from typing import Any, Dict, Optional

try:
    # optional: access DB to find project documents
    from ..core.database import SessionLocal
    from ..models import Document
except Exception:
    SessionLocal = None
    Document = None


async def parse(file_path: str) -> Dict[str, Any]:
    loop = asyncio.get_running_loop()

    def _read(path: str) -> str:
        try:
            p = Path(path)
            return p.read_text(errors="ignore")
        except Exception:
            return ""

    text = await loop.run_in_executor(None, _read, file_path)
    words = text.split()
    return {
        "text": text,
        "word_count": len(words),
        "preview": text[:200],
    }


async def chat(project_id: int, user_id: int, message: str, db: Optional[Any] = None) -> Dict[str, Any]:
    # Try to include the latest document text for the project if DB is available
    doc_preview: Optional[str] = None
    if db is not None and Document:
        doc = db.query(Document).filter(Document.project_id == project_id).order_by(Document.uploaded_at.desc()).first()
        if doc and doc.extracted_data and isinstance(doc.extracted_data, dict):
            doc_preview = str(doc.extracted_data.get("text", ""))[:200]
    elif SessionLocal and Document:
        loop = asyncio.get_running_loop()

        def _fetch(pid: int):
            db = SessionLocal()
            try:
                doc = db.query(Document).filter(Document.project_id == pid).order_by(Document.uploaded_at.desc()).first()
                if doc and doc.extracted_data and isinstance(doc.extracted_data, dict):
                    return str(doc.extracted_data.get("text", ""))[:200]
                return None
            finally:
                db.close()

        doc_preview = await loop.run_in_executor(None, _fetch, project_id)

    base = f"Echo: {message}"
    if doc_preview:
        base += f"\nContext from latest document: {doc_preview}"

    return {"response": base}
