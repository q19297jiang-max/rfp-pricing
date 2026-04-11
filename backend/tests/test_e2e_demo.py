"""End-to-end demo test that exercises document upload -> parse -> chat flow.

This test uses the TestClient to simulate uploading a text file, waits
for parsing to complete, then invokes the chat endpoint which should
include parsed text (via the local skill) in its response.
"""
import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.core import config
from app.models import User, Project
from app.core.security import create_access_token, get_password_hash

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
        username="e2euser",
        email="e2e@example.com",
        hashed_password=get_password_hash("testpass"),
        role="admin",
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


def test_e2e_upload_and_chat(client, db_session, test_user, auth_headers, tmp_path):
    # ensure we use local skill and background parsing via FastAPI BackgroundTasks
    config.settings.PARSER_MODE = "local"
    config.settings.CHAT_MODE = "local"
    # disable Celery path by clearing broker/url
    config.settings.CELERY_BROKER_URL = None
    config.settings.REDIS_URL = None

    # create project
    project = Project(name="E2EProject", customer_name="C", owner_id=test_user.id)
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    # upload a simple text file
    content = b"Essential requirement: PCI-DSS compliance in Singapore"
    files = {"file": ("sample.txt", content, "text/plain")}
    resp = client.post(f"/api/v1/projects/{project.id}/documents", headers=auth_headers, files=files)
    assert resp.status_code in (200, 201)
    data = resp.json()
    doc_id = data.get("document_id") or data.get("id")
    assert doc_id

    # poll status until completed (BackgroundTasks should have processed it)
    for _ in range(10):
        status_resp = client.get(f"/api/v1/documents/{doc_id}/status", headers=auth_headers)
        assert status_resp.status_code == 200
        if status_resp.json().get("status") == "completed":
            break
        time.sleep(0.5)

    # call chat endpoint which should include parsed content
    chat_resp = client.post(f"/api/v1/projects/{project.id}/chat", json={"message": "Summarize"}, headers=auth_headers)
    assert chat_resp.status_code == 200
    assert "response" in chat_resp.json()
    assert "PCI-DSS" in chat_resp.json()["response"] or "Essential requirement" in chat_resp.json()["response"]
