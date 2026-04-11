"""Requirement extraction service using local LLM."""
import logging
import os
import tempfile
from pathlib import Path
from typing import Dict, Any
from app.services.ai.llm_client import llm_client
from app.services.ai.prompts import get_extraction_prompt
from app.config.ai_config import ai_settings

logger = logging.getLogger(__name__)


class RequirementExtractor:
    """Extract requirements from documents using local LLM."""

    async def extract_from_file(self, file_path: str) -> Dict[str, Any]:
        """Extract requirements from a document file.

        Args:
            file_path: Path to the document (PDF, DOCX, TXT, XLSX)

        Returns:
            Structured requirements dict
        """
        if not ai_settings.enable_requirement_extraction:
            return self._empty_result("Feature extraction disabled")

        try:
            # Read file content
            content = await self._read_file(file_path)
            doc_type = Path(file_path).suffix.lower()

            # Truncate content if too long (context window limit)
            max_content_length = 8000  # Leave room for prompt
            if len(content) > max_content_length:
                content = content[:max_content_length] + "\n...[truncated]"

            # Build prompt
            prompt = get_extraction_prompt(doc_type, content)

            # Call Ollama
            result = await llm_client.generate_json(
                prompt=prompt,
                temperature=0.1,  # Very low temp for extraction accuracy
            )

            logger.info(f"Successfully extracted requirements from {doc_type} file")
            return result

        except Exception as e:
            logger.error(f"Failed to extract requirements: {e}")
            return self._empty_result(str(e))

    async def extract_from_text(self, text: str, doc_type: str = ".txt") -> Dict[str, Any]:
        """Extract requirements from text content.

        Args:
            text: Text content to extract from
            doc_type: Document type hint

        Returns:
            Structured requirements dict
        """
        if not ai_settings.enable_requirement_extraction:
            return self._empty_result("Feature extraction disabled")

        try:
            # Truncate content if too long
            max_content_length = 8000
            content = text[:max_content_length]
            if len(text) > max_content_length:
                content += "\n...[truncated]"

            prompt = get_extraction_prompt(doc_type, content)

            result = await llm_client.generate_json(
                prompt=prompt,
                temperature=0.1,
            )

            return result

        except Exception as e:
            logger.error(f"Failed to extract from text: {e}")
            return self._empty_result(str(e))

    async def _read_file(self, file_path: str) -> str:
        """Read file content based on type."""
        suffix = Path(file_path).suffix.lower()

        # Simple text files
        if suffix in [".txt", ".md", ".json"]:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()

        # PDF files
        if suffix == ".pdf":
            try:
                from langchain_community.document_loaders import PyPDFLoader
                loader = PyPDFLoader(file_path)
                docs = loader.load()
                return "\n".join(d.page_content for d in docs)
            except ImportError:
                logger.warning("langchain-community not installed, using basic PDF reader")
                # Fallback to basic text extraction
                return self._read_pdf_basic(file_path)

        # Word documents
        elif suffix == ".docx":
            try:
                from langchain_community.document_loaders import Docx2txtLoader
                loader = Docx2txtLoader(file_path)
                docs = loader.load()
                return "\n".join(d.page_content for d in docs)
            except ImportError:
                logger.warning("langchain-community not installed for DOCX")
                return self._read_docx_basic(file_path)

        # Excel files
        elif suffix in [".xlsx", ".xls"]:
            try:
                from langchain_community.document_loaders import UnstructuredExcelLoader
                loader = UnstructuredExcelLoader(file_path)
                docs = loader.load()
                return "\n".join(d.page_content for d in docs)
            except ImportError:
                logger.warning("langchain-community not installed for Excel")
                return self._read_excel_basic(file_path)

        else:
            raise ValueError(f"Unsupported file type: {suffix}")

    def _read_pdf_basic(self, file_path: str) -> str:
        """Basic PDF reader fallback."""
        try:
            import pypdf
            with open(file_path, "rb") as f:
                reader = pypdf.PdfReader(f)
                text = ""
                for page in reader.pages:
                    text += page.extract_text() + "\n"
                return text
        except ImportError:
            return "[PDF reading requires pypdf: pip install pypdf]"

    def _read_docx_basic(self, file_path: str) -> str:
        """Basic DOCX reader fallback."""
        try:
            import docx
            doc = docx.Document(file_path)
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
            return text
        except ImportError:
            return "[DOCX reading requires python-docx: pip install python-docx]"

    def _read_excel_basic(self, file_path: str) -> str:
        """Basic Excel reader fallback."""
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True)
            text = ""
            for sheet in wb.worksheets:
                text += f"\n--- Sheet: {sheet.title} ---\n"
                for row in sheet.iter_rows(values_only=True):
                    text += "\t".join(str(cell) if cell is not None else "" for cell in row) + "\n"
            return text
        except ImportError:
            return "[Excel reading requires openpyxl: pip install openpyxl]"

    def _empty_result(self, error_msg: str = "") -> Dict[str, Any]:
        """Return empty structure on error."""
        return {
            "features": [],
            "volume_metrics": {},
            "customizations": [],
            "technical_requirements": [],
            "compliance_requirements": [],
            "timeline": {},
            "confidence_score": 0.0,
            "error": error_msg,
        }


# Singleton instance
requirement_extractor = RequirementExtractor()
