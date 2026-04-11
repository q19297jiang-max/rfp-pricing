"""Unit tests for the Celery document processing task."""
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import Document, Project, User, RoleEnum
from app.tasks.document_tasks import process_document
from app.core.security import get_password_hash
from app.core import config
import pytest

# Use in-memory SQLite for tests (StaticPool ensures same database for all connections)
from sqlalchemy.pool import StaticPool
TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db(tmp_path):
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    # create an admin user and project to satisfy foreign keys
    user = User(username="u", email="a@b.com", hashed_password=get_password_hash("x"), role=RoleEnum.ADMIN, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    project = Project(name="p", customer_name="c", owner_id=user.id)
    db.add(project)
    db.commit()
    db.refresh(project)
    yield db
    db.close()
    Base.metadata.drop_all(bind=engine)


def test_process_document_task(tmp_path, setup_db):
    """Invoking the Celery task should update document status and data."""
    db = setup_db
    # create dummy document record
    p = tmp_path / "foo.txt"
    p.write_text("test")

    doc = Document(project_id=1, filename="foo.txt", file_type="txt", file_size=4, s3_key=str(p), parse_status="pending")
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # force parser to just return fixed dict
    class FakeParser:
        async def parse(self, path):
            return {"ok": True}

    # monkeypatch the parser class used by the task
    import app.services.document_parser as dp_mod
    orig_cls = dp_mod.AiSkillParser
    dp_mod.AiSkillParser = lambda: FakeParser()
    # also ensure the task uses our test database session
    import app.tasks.document_tasks as dt_mod
    orig_session = dt_mod.SessionLocal
    dt_mod.SessionLocal = TestingSessionLocal

    # call task synchronously
    process_document(doc.id, str(p))

    updated = db.query(Document).filter(Document.id == doc.id).first()
    # refresh from DB to clear any identity map caching
    db.refresh(updated)
    assert updated.parse_status == "completed"
    assert updated.extracted_data == {"ok": True}

    # restore
    dp_mod.AiSkillParser = orig_cls
    dt_mod.SessionLocal = orig_session
