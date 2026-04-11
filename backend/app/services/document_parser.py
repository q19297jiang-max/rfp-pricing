"""Document parsing abstraction and simple AI-skill-backed implementation."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict
import inspect
import importlib
import re

PdfMinerLoader = None
UnstructuredWordDocumentLoader = None
UnstructuredExcelLoader = None


def _resolve_langchain_loaders() -> None:
    """Resolve optional langchain loaders lazily.

    Supports both legacy ``langchain.document_loaders`` and newer
    ``langchain_community.document_loaders`` paths.
    """
    global PdfMinerLoader, UnstructuredWordDocumentLoader, UnstructuredExcelLoader
    if PdfMinerLoader is not None or UnstructuredWordDocumentLoader is not None or UnstructuredExcelLoader is not None:
        return

    candidates = (
        "langchain_community.document_loaders",
        "langchain.document_loaders",
    )

    for module_path in candidates:
        try:
            module = importlib.import_module(module_path)
            PdfMinerLoader = getattr(module, "PdfMinerLoader", None)
            UnstructuredWordDocumentLoader = getattr(module, "UnstructuredWordDocumentLoader", None)
            UnstructuredExcelLoader = getattr(module, "UnstructuredExcelLoader", None)
            break
        except Exception:
            continue


def _looks_like_meaningful_text(text: str) -> bool:
    sample = (text or "")[:5000]
    if len(sample.strip()) < 80:
        return False
    visible = [ch for ch in sample if not ch.isspace()]
    if not visible:
        return False

    printable_ratio = sum(1 for ch in visible if ch.isprintable()) / len(visible)
    alpha_ratio = sum(1 for ch in visible if ch.isalpha()) / len(visible)
    word_count = len(re.findall(r"[A-Za-z]{3,}", sample))
    return printable_ratio >= 0.9 and alpha_ratio >= 0.2 and word_count >= 10


def _extract_pdf_text(p: Path) -> str:
    """Best-effort PDF text extraction using available libraries.

    Order:
    1) pypdf (fast, common)
    2) pdfplumber (good for some layouts)
    3) langchain PdfMinerLoader if available
    """
    # 1) pypdf
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(p))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(pages).strip()
        if _looks_like_meaningful_text(text):
            return text
    except Exception:
        pass

    # 2) pdfplumber
    try:
        import pdfplumber  # type: ignore

        chunks = []
        with pdfplumber.open(str(p)) as pdf:
            for page in pdf.pages:
                chunks.append(page.extract_text() or "")
        text = "\n\n".join(chunks).strip()
        if _looks_like_meaningful_text(text):
            return text
    except Exception:
        pass

    # 3) langchain pdfminer loader
    _resolve_langchain_loaders()
    if PdfMinerLoader is not None:
        try:
            loader = PdfMinerLoader(str(p))
            docs = loader.load()
            text = "\n\n".join(d.page_content for d in docs).strip()
            if _looks_like_meaningful_text(text):
                return text
        except Exception:
            pass

    return ""


class BaseParser(ABC):
    """Abstract parser interface for documents."""

    @abstractmethod
    async def parse(self, file_path: str) -> Dict[str, Any]:
        """Read the given file and return a JSON-serializable dict result."""


from ..core.config import settings


class AiSkillParser(BaseParser):
    """Parser that delegates to an AI skill installed on the server.

    Selection is driven by ``settings.PARSER_MODE``:

    * ``local`` – attempt to load and invoke a module specified by
      ``settings.PARSER_LOCAL_SKILL`` (dotted import path).  This allows
      you to install real skills from Anthropic, OpenAI, Google, etc. on
      the machine and call them directly without any network traffic.
    * ``fallback`` – use builtin loaders (langchain) or raw text.

    The actual implementation of the local skill should expose a
    callable `parse(file_path: str) -> dict`.  An example stub:

        def parse(file_path):
            from skills.pdf import parse_pdf
            return parse_pdf(file_path)

    In development the ``fallback`` mode is convenient; production can
    switch to ``local`` via environment variable.
    """

    def _call_local_skill(self, file_path: str) -> Dict[str, Any]:
        """Invoke the configured local parsing skill.

        The skill path is defined by :data:`settings.PARSER_LOCAL_SKILL` as a
        dotted import string pointing to a module that exposes a
        ``parse`` callable.

        Example setting value::

            rfp_pricing_skill.parsers.pdf

        If ``PARSER_LOCAL_SKILL`` is unset or the import fails we raise
        ``NotImplementedError`` which signals the caller to fall back to the
        lightweight loaders.
        """
        skill_path = settings.PARSER_LOCAL_SKILL
        if not skill_path:
            raise NotImplementedError("no local parser configured")

        try:
            module = __import__(skill_path, fromlist=["*"])
        except ImportError as exc:
            raise NotImplementedError(f"couldn't import skill {skill_path}: {exc}")

        if not hasattr(module, "parse") or not callable(module.parse):
            raise NotImplementedError(f"skill {skill_path} has no callable parse()")

        parse_fn = getattr(module, "parse")
        return parse_fn(file_path)

    async def parse(self, file_path: str) -> Dict[str, Any]:
        p = Path(file_path)

        # respect configuration. ``fallback`` bypasses local skill.
        # ``local`` attempts local skill first and degrades to fallback.
        if settings.PARSER_MODE == "local":
            try:
                local_result = self._call_local_skill(str(p))
                if inspect.isawaitable(local_result):
                    return await local_result
                return local_result
            except NotImplementedError:
                pass

        suffix = p.suffix.lower()
        _resolve_langchain_loaders()

        if suffix == ".pdf":
            text = _extract_pdf_text(p)
            if text:
                return {"text": text}
            return {
                "text": "",
                "parse_error": (
                    "Unable to extract readable text from PDF. "
                    "If this is a scanned PDF, run OCR first and re-upload."
                ),
            }
        elif suffix in {".doc", ".docx"}:
            loader_cls = UnstructuredWordDocumentLoader
        elif suffix in {".xls", ".xlsx"}:
            loader_cls = UnstructuredExcelLoader
        else:
            # fallback to reading raw bytes as text
            return {"text": p.read_text(errors="ignore")}

        if loader_cls is None:
            # langchain not installed; return raw text
            return {"text": p.read_text(errors="ignore")}

        # load documents and concatenate
        loader = loader_cls(str(p))
        docs = loader.load()
        full_text = "\n\n".join(d.page_content for d in docs)
        return {"text": full_text}
