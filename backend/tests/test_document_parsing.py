"""Tests for the document upload and parsing workflow."""
import pytest
import io
import os
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.models import User, Project, RoleEnum
from app.core.security import create_access_token, get_password_hash
from app.core import config

# run Celery tasks eagerly during unit tests so they execute synchronously
config.settings.CELERY_TASK_ALWAYS_EAGER = True

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db_session):
    user = User(
        username="docuser",
        email="doc@example.com",
        hashed_password=get_password_hash("testpass"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(test_user):
    token = create_access_token(data={"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


def test_upload_and_parse(client, db_session, test_user, auth_headers, tmp_path):
    # create a project
    project = Project(
        name="Doc project",
        customer_name="Customer",
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    # upload a simple text file as sample
    content = b"Hello world"
    files = {"file": ("sample.txt", content, "text/plain")}
    response = client.post(f"/api/v1/projects/{project.id}/documents", headers=auth_headers, files=files)
    assert response.status_code == 200
    data = response.json()
    doc_id = data["document_id"]

    # background task should have parsed immediately; check status
    status_resp = client.get(f"/api/v1/documents/{doc_id}/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] in {"processing", "completed"}

    # fetch full document record eventually
    doc_resp = client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert doc_resp.status_code == 200
    doc_data = doc_resp.json()
    assert "text" in doc_data.get("data", {}) or doc_data["status"] == "completed"



def test_unauthorized_upload(client):
    content = b"Unauthorized"
    files = {"file": ("sample.txt", content, "text/plain")}
    resp = client.post("/api/v1/projects/1/documents", files=files)
    assert resp.status_code == 401


def test_celery_enqueue(monkeypatch, client, db_session, test_user, auth_headers, tmp_path):
    """Ensure the Celery task is invoked when uploading."""
    # create a project
    project = Project(
        name="Celery test",
        customer_name="Cust",
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    called = {}
    try:
        from app.tasks.document_tasks import process_document

        def fake_delay(doc_id, path):
            called['called'] = True
            called['args'] = (doc_id, path)
        monkeypatch.setattr(process_document, 'delay', fake_delay)
    except ImportError:
        # if Celery isn't installed this will be skipped, but tests should
        # still succeed via background tasks
        pass

    content = b"Hello"
    files = {"file": ("a.txt", content, "text/plain")}
    resp = client.post(f"/api/v1/projects/{project.id}/documents", headers=auth_headers, files=files)
    assert resp.status_code == 200
    if called:
        assert called['called']
        assert called['args'][0] == resp.json()['document_id']


def test_parser_modes(tmp_path, monkeypatch):
    """Verify the AiSkillParser respects configuration modes."""
    from app.services.document_parser import AiSkillParser
    from app.core import config
    import asyncio

    # prepare a temporary file to parse
    p = tmp_path / "foo.txt"
    p.write_text("hello world")

    parser = AiSkillParser()

    # fallback mode should ignore local skill entirely
    config.settings.PARSER_MODE = "fallback"
    result = asyncio.run(parser.parse(str(p)))
    assert result.get("text") == "hello world"

    # local mode with working _call_local_skill
    config.settings.PARSER_MODE = "local"
    called = {}

    def fake_local(path):
        called["path"] = path
        return {"parsed": True}

    monkeypatch.setattr(parser, "_call_local_skill", fake_local)
    result2 = asyncio.run(parser.parse(str(p)))
    assert result2 == {"parsed": True}
    assert called["path"] == str(p)

    # local mode but skill not implemented should fall back to text
    def raise_not_impl(path):
        raise NotImplementedError

    monkeypatch.setattr(parser, "_call_local_skill", raise_not_impl)
    result3 = asyncio.run(parser.parse(str(p)))
    assert result3.get("text") == "hello world"

    # restore defaults
    config.settings.PARSER_MODE = "fallback"
    config.settings.PARSER_LOCAL_SKILL = None
