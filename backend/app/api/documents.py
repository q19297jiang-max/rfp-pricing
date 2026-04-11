"""Document upload and status endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from sqlalchemy.orm import Session
from uuid import uuid4
import os

from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission
from ..models import User, Document
from ..services.document_parser import AiSkillParser

router = APIRouter()

UPLOAD_DIR = "./uploads"  # local fallback; in prod use S3


@router.post(
    "/projects/{project_id}/documents",
    response_model=None,
    responses={
        200: {"description": "Document accepted for parsing"},
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"},
    },
)
async def upload_document(
    project_id: int,
    file: UploadFile = File(...),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Upload a document and start asynchronous parsing."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    # save file to disk
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    extension = file.filename.split('.')[-1]
    filename = f"{uuid4()}.{extension}"
    file_path = os.path.join(UPLOAD_DIR, filename)

    with open(file_path, "wb") as f:
        f.write(await file.read())

    # create document record
    db_doc = Document(
        project_id=project_id,
        filename=file.filename,
        file_type=extension,
        file_size=os.path.getsize(file_path),
        s3_key=file_path,  # misuse field for storage path in this simple version
        parse_status="pending",
    )
    db.add(db_doc)
    db.commit()
    db.refresh(db_doc)

    # enqueue parsing job. prefer Celery if broker is configured, otherwise
    # fall back to synchronous invocation for tests/demo.
    from ..core.config import settings
    if settings.CELERY_BROKER_URL or settings.REDIS_URL:
        try:
            from ..tasks.document_tasks import process_document

            process_document.delay(db_doc.id, file_path)
        except ImportError:
            # Celery not installed or misconfigured; run inline
            await _process_document_inline(db, db_doc.id, file_path)
    else:
        # synchronous fallback (no background tasks)
        await _process_document_inline(db, db_doc.id, file_path)

    return {"document_id": db_doc.id, "status": db_doc.parse_status}


async def _process_document_inline(db: Session, doc_id: int, path: str):
    """Parse a document using the current request DB session."""
    try:
        parser = AiSkillParser()
        results = await parser.parse(path)

        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.extracted_data = results
            doc.parse_status = "completed"
            db.commit()
            db.refresh(doc)
    except Exception as e:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.parse_status = "failed"
            doc.parse_error = str(e)
            db.commit()


@router.get(
    "/documents/{doc_id}",
    response_model=dict,
    responses={
        200: {"description": "Document metadata and parsed data"},
        401: {"description": "Unauthorized"},
        404: {"description": "Not found"},
    },
)
async def get_document(doc_id: int, current_user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    # simple permission check omitted for brevity
    return {"id": doc.id, "status": doc.parse_status, "data": doc.extracted_data}


@router.get(
    "/documents/{doc_id}/status",
    response_model=dict,
    responses={
        200: {"description": "Document parse status"},
        404: {"description": "Not found"},
    },
)
async def document_status(doc_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return {"status": doc.parse_status}
