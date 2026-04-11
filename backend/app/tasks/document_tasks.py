from celery import shared_task
import asyncio

from ..core.database import SessionLocal
from ..models import Document


@shared_task(bind=True)
def process_document(self, doc_id: int, path: str):
    """Celery task to parse a document and store results.

    This is essentially the same logic that was previously executed
    in FastAPI ``BackgroundTasks`` but moved to a queue worker so that
    large documents do not block HTTP requests.
    """
    db = SessionLocal()
    try:
        from ..services.document_parser import AiSkillParser

        parser = AiSkillParser()
        # parser.parse is async, use asyncio.run to execute in this sync context
        results = asyncio.run(parser.parse(path))

        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.extracted_data = results
            doc.parse_status = "completed"
            db.commit()
    except Exception as e:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.parse_status = "failed"
            doc.parse_error = str(e)
            db.commit()
        # re-raise so Celery records the failure
        raise
    finally:
        db.close()
