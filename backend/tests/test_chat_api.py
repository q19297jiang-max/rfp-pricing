"""Tests for the chat API."""
import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.core import config
from app.api import chat as chat_api
from app.models import User, Project, RoleEnum, Document, PricingCategory, PricingItem, CostTypeEnum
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
        username="chatuser",
        email="chat@example.com",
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


def test_project_chat(client, db_session, test_user, auth_headers):
    # create a project
    project = Project(name="ChatProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "Hello assistant"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "response" in data
    assert "Received" in data["response"] or isinstance(data["response"], str)


def test_chat_health_endpoint_returns_runtime_diagnostics(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        chat_api,
        "_check_ollama_status",
        lambda *_args, **_kwargs: (True, True, False, []),
    )

    resp = client.get("/api/v1/chat/health", headers=auth_headers)
    assert resp.status_code == 200

    data = resp.json()
    assert "chat_mode" in data
    assert "agent_engine" in data
    assert "llm_provider" in data
    assert "llm_provider_effective" in data
    assert "service_build" in data
    assert "local_skills" in data
    assert isinstance(data["local_skills_count"], int)
    assert data["ollama_reachable"] is True


def test_project_chat_local_mode_uses_request_db_document_context(client, db_session, test_user, auth_headers):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = "app.local_skills.sample_skill"
    config.settings.CHAT_LOCAL_SKILLS = None

    try:
        project = Project(name="ChatLocalProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        marker = "UNIQUE_TEST_MARKER_8fd5e6a3"
        doc = Document(
            project_id=project.id,
            filename="sample.txt",
            file_type="txt",
            file_size=10,
            s3_key="tests/sample.txt",
            parse_status="completed",
            extracted_data={"text": f"Important context: {marker}"},
        )
        db_session.add(doc)
        db_session.commit()

        payload = {"message": "Summarize"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "response" in data
        assert marker in data["response"]
        assert data["agent_mode"] == "llm_common_agent"
        assert any(step.startswith("agent_route:common") for step in data["agent_trace"])
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills


def test_project_chat_local_mode_routes_to_named_skill_alias(client, db_session, test_user, auth_headers):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = (
        "sample=app.local_skills.sample_skill,echo=app.local_skills.echo_skill"
    )
    config.settings.CHAT_LOCAL_SKILL_POLICY = "skill_only"
    config.settings.CHAT_FORCED_SKILL_POLICY = "skill_only"

    try:
        project = Project(name="ChatAliasProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill echo summarize this message"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "[echo-skill] summarize this message"
        assert data["agent_mode"] == "local_skill_agent"
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_local_mode_unknown_skill_alias_returns_guidance(client, db_session, test_user, auth_headers):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "sample=app.local_skills.sample_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "skill_only"
    config.settings.CHAT_FORCED_SKILL_POLICY = "skill_only"

    try:
        project = Project(name="ChatAliasUnknownProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill notfound summarize this message"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert "not configured" in data["response"]
        assert "sample" in data["response"]
        assert data["agent_mode"] == "local_skill_agent"
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_local_mode_forced_alias_overrides_pricing_intent(client, db_session, test_user, auth_headers):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "skill_only"
    config.settings.CHAT_FORCED_SKILL_POLICY = "skill_only"

    try:
        project = Project(name="ChatForcedAliasProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill echo price for SKU VM-STD-001"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "[echo-skill] price for SKU VM-STD-001"
        assert data["agent_mode"] == "local_skill_agent"
        assert any(step.startswith("local_skill:selected_alias:echo") for step in data["agent_trace"])
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_local_mode_catalog_skill_lists_items(client, db_session, test_user, auth_headers):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "catalog=app.local_skills.catalog_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "skill_only"
    config.settings.CHAT_FORCED_SKILL_POLICY = "skill_only"

    try:
        project = Project(name="ChatCatalogSkillProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)

        category = PricingCategory(name="Compute", description="Compute", level=1)
        db_session.add(category)
        db_session.flush()

        sku_item = PricingItem(
            category_id=category.id,
            sku="VM-CATALOG-001",
            name="Catalog VM",
            description="Virtual machine for catalog skill",
            vendor="Azure",
            price=321,
            currency="USD",
            cost_type=CostTypeEnum.CLOUD,
            unit="each",
            is_active=True,
        )
        db_session.add(sku_item)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill catalog list vm"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert "[catalog-skill]" in data["response"]
        assert "VM-CATALOG-001" in data["response"]
        assert data["agent_mode"] == "local_skill_agent"
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_local_mode_skills_hub_discovers_downloaded_skills(
    client,
    db_session,
    test_user,
    auth_headers,
    tmp_path,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    original_skills_root = os.environ.get("CHAT_SKILLS_ROOT")

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "skills=app.local_skills.skills_hub_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "skill_only"
    config.settings.CHAT_FORCED_SKILL_POLICY = "skill_only"

    skill_root = tmp_path / "myskills"
    skill_root.mkdir(parents=True, exist_ok=True)

    xlsx_dir = skill_root / "xlsx"
    xlsx_dir.mkdir()
    (xlsx_dir / "SKILL.md").write_text(
        """---\nname: xlsx\ndescription: spreadsheet creation and analysis\n---\n# XLSX\n"""
    )

    pdf_dir = skill_root / "pdf"
    pdf_dir.mkdir()
    (pdf_dir / "SKILL.md").write_text(
        """---\nname: pdf\ndescription: PDF extraction and form filling\n---\n# PDF\n"""
    )

    os.environ["CHAT_SKILLS_ROOT"] = str(skill_root)

    try:
        project = Project(name="ChatSkillsHubProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill skills find spreadsheet"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert "[skills-hub]" in data["response"]
        assert "xlsx" in data["response"].lower()
        assert data["agent_mode"] == "local_skill_agent"
    finally:
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy
        if original_skills_root is None:
            os.environ.pop("CHAT_SKILLS_ROOT", None)
        else:
            os.environ["CHAT_SKILLS_ROOT"] = original_skills_root


def test_project_chat_forced_skill_ai_required_returns_error_when_synthesis_unavailable(
    client,
    db_session,
    test_user,
    auth_headers,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "ai_preferred"
    config.settings.CHAT_FORCED_SKILL_POLICY = "ai_required"

    try:
        from app.services.chat_service import chat_service

        original_synth = chat_service._synthesize_local_skill_response
        chat_service._synthesize_local_skill_response = lambda **kwargs: None

        project = Project(name="ChatForcedAiRequiredProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill echo estimate this"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "[echo-skill] estimate this"
        assert data["agent_mode"] == "local_skill_agent"
        assert data["skill_invoked"] is True
        assert data["execution_policy"] == "ai_required"
        assert data["llm_used"] is False
        assert data["execution_policy_effective"] == "direct_skill_output"
        assert data["skill_alias"] == "echo"
    finally:
        chat_service._synthesize_local_skill_response = original_synth
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_forced_skill_ai_required_uses_synthesized_response(
    client,
    db_session,
    test_user,
    auth_headers,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "ai_preferred"
    config.settings.CHAT_FORCED_SKILL_POLICY = "ai_required"

    try:
        from app.services.chat_service import chat_service

        original_synth = chat_service._synthesize_local_skill_response
        chat_service._synthesize_local_skill_response = lambda **kwargs: "SYNTHESIZED: final answer"

        project = Project(name="ChatForcedAiSynthProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "/skill echo estimate this"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "SYNTHESIZED: final answer"
        assert data["agent_mode"] == "local_skill_agent"
        assert data["skill_invoked"] is True
        assert data["execution_policy"] == "ai_required"
        assert data["llm_used"] is True
        assert data["skill_alias"] == "echo"
        assert data["skill_module"] == "app.local_skills.echo_skill"
    finally:
        chat_service._synthesize_local_skill_response = original_synth
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy


def test_project_chat_local_mode_ai_required_returns_error_when_synthesis_unavailable(
    client,
    db_session,
    test_user,
    auth_headers,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    original_engine = config.settings.CHAT_AGENT_ENGINE
    original_runtime_config = config.settings.CHAT_RUNTIME_CONFIG_FILE

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "ai_required"
    config.settings.CHAT_FORCED_SKILL_POLICY = "ai_required"
    config.settings.CHAT_AGENT_ENGINE = "deterministic"
    config.settings.CHAT_RUNTIME_CONFIG_FILE = ""  # disable JSON override

    try:
        from app.services.chat_service import chat_service

        original_synth = chat_service._synthesize_local_skill_response
        chat_service._synthesize_local_skill_response = lambda **kwargs: None

        project = Project(name="ChatLocalAiRequiredProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "echo this message"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "[echo-skill] echo this message"
        assert data["agent_mode"] == "local_skill_agent"
        assert data["skill_invoked"] is True
        assert data["execution_policy"] == "ai_required"
        assert data["llm_used"] is False
        assert data["execution_policy_effective"] == "direct_skill_output"
        assert data["skill_alias"] == "echo"
    finally:
        chat_service._synthesize_local_skill_response = original_synth
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy
        config.settings.CHAT_AGENT_ENGINE = original_engine
        config.settings.CHAT_RUNTIME_CONFIG_FILE = original_runtime_config


def test_project_chat_local_mode_ai_required_uses_synthesized_response(
    client,
    db_session,
    test_user,
    auth_headers,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_chat_skill = config.settings.CHAT_LOCAL_SKILL
    original_chat_skills = config.settings.CHAT_LOCAL_SKILLS
    original_local_policy = config.settings.CHAT_LOCAL_SKILL_POLICY
    original_forced_policy = config.settings.CHAT_FORCED_SKILL_POLICY
    original_engine = config.settings.CHAT_AGENT_ENGINE
    original_runtime_config = config.settings.CHAT_RUNTIME_CONFIG_FILE

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_LOCAL_SKILL = None
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"
    config.settings.CHAT_LOCAL_SKILL_POLICY = "ai_required"
    config.settings.CHAT_FORCED_SKILL_POLICY = "ai_required"
    config.settings.CHAT_AGENT_ENGINE = "deterministic"
    config.settings.CHAT_RUNTIME_CONFIG_FILE = ""  # disable JSON override

    try:
        from app.services.chat_service import chat_service

        original_synth = chat_service._synthesize_local_skill_response
        chat_service._synthesize_local_skill_response = lambda **kwargs: "SYNTHESIZED: local mode answer"

        project = Project(name="ChatLocalAiSynthProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "echo this message"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "SYNTHESIZED: local mode answer"
        assert data["agent_mode"] == "local_skill_agent"
        assert data["skill_invoked"] is True
        assert data["execution_policy"] == "ai_required"
        assert data["llm_used"] is True
        assert data["skill_alias"] == "echo"
        assert data["skill_module"] == "app.local_skills.echo_skill"
    finally:
        chat_service._synthesize_local_skill_response = original_synth
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_LOCAL_SKILL = original_chat_skill
        config.settings.CHAT_LOCAL_SKILLS = original_chat_skills
        config.settings.CHAT_LOCAL_SKILL_POLICY = original_local_policy
        config.settings.CHAT_FORCED_SKILL_POLICY = original_forced_policy
        config.settings.CHAT_AGENT_ENGINE = original_engine
        config.settings.CHAT_RUNTIME_CONFIG_FILE = original_runtime_config


def test_project_chat_catalog_first_pricing_with_quantity(client, db_session, test_user, auth_headers):
    project = Project(name="CatalogPriceProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Virtual compute", level=1)
    db_session.add(category)
    db_session.flush()

    sku_item = PricingItem(
        category_id=category.id,
        sku="VM-STD-001",
        name="Standard VM",
        description="Virtual machine server",
        vendor="Azure",
        price=100,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(sku_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "What is the price for 2 servers SKU VM-STD-001?"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "Grounded pricing calculation summary:" in text
    assert "VM-STD-001" in text
    assert "2 * 0.00M = 0.00M USD [catalog]" in text
    assert "Grand total: 0.00M USD" in text
    assert resp.json()["pricing_result"]["total_price"] == "200.00"
    assert resp.json()["sources"][0]["source_type"] == "catalog"
    assert resp.json()["fallback_used"] is False
    assert resp.json()["confidence"] == "high"
    assert resp.json()["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert "agent:sku_orchestrator:start" in resp.json()["agent_trace"]


def test_project_chat_catalog_pricing_supports_star_multiplier_syntax(client, db_session, test_user, auth_headers):
    project = Project(name="CatalogMultiplierProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Virtual compute", level=1)
    db_session.add(category)
    db_session.flush()

    sku_item = PricingItem(
        category_id=category.id,
        sku="VM-STAR-001",
        name="Star VM",
        description="Virtual machine server",
        vendor="Azure",
        price=125,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(sku_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "Please calculate 2 * VM-STAR-001"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "Grounded pricing calculation summary:" in text
    assert "2 * 0.00M = 0.00M USD [catalog]" in text
    assert "VM-STAR-001" in text
    assert resp.json()["pricing_result"]["total_price"] == "250.00"


def test_project_chat_catalog_pricing_multi_item_sum(client, db_session, test_user, auth_headers):
    project = Project(name="CatalogMultiProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Compute resources", level=1)
    db_session.add(category)
    db_session.flush()

    vm_item = PricingItem(
        category_id=category.id,
        sku="VM-MULTI-001",
        name="Multi VM",
        description="Compute VM",
        vendor="Azure",
        price=100,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_item = PricingItem(
        category_id=category.id,
        sku="DB-MULTI-001",
        name="Multi DB",
        description="Managed database",
        vendor="Azure",
        price=80,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(vm_item)
    db_session.add(db_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "Price for 2 * VM-MULTI-001 and 3 * DB-MULTI-001"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "Grounded pricing calculation summary:" in text
    assert "2 * 0.00M = 0.00M USD [catalog]" in text
    assert "3 * 0.00M = 0.00M USD [catalog]" in text
    assert "Grand total: 0.00M USD" in text
    assert resp.json()["pricing_result"]["matched_item"] == "2 item(s)"
    assert resp.json()["pricing_result"]["total_price"] == "440.00"
    assert len(resp.json()["sources"]) == 2
    assert resp.json()["fallback_used"] is False
    assert resp.json()["confidence"] == "high"


def test_project_chat_document_fallback_pricing_with_source(client, db_session, test_user, auth_headers):
    project = Project(name="DocFallbackProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    doc = Document(
        project_id=project.id,
        filename="uploaded_pricing.txt",
        file_type="txt",
        file_size=128,
        s3_key="tests/uploaded_pricing.txt",
        parse_status="completed",
        extracted_data={
            "text": "Compute VM price list: SKU DOC-VM-1 unit price USD 150 per VM"
        },
    )
    db_session.add(doc)
    db_session.commit()

    payload = {"message": "Need price for 2 VMs SKU DOC-VM-1"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "Grounded pricing calculation summary:" in text
    assert "DOC-VM-1" in text
    assert "2 * 0.00M = 0.00M USD [document]" in text
    assert "Grand total: 0.00M USD" in text
    assert resp.json()["pricing_result"]["total_price"] == "300.00"
    assert resp.json()["sources"][0]["source_type"] == "document"
    assert resp.json()["fallback_used"] is True
    assert resp.json()["confidence"] == "medium"
    assert resp.json()["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert "tool:catalog_lookup:start" in resp.json()["agent_trace"]
    assert "tool:catalog_lookup:resolved=0" in resp.json()["agent_trace"]
    assert "tool:document_lookup:start" in resp.json()["agent_trace"]


def test_project_chat_ignores_gibberish_document_text_for_price(client, db_session, test_user, auth_headers):
    project = Project(name="DocNoiseProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    noisy_text = "\x02=\x15$H؛`=ncE\x0e)l\x1ar3H4$0\x15^rvmsi4az3I3DwrLL\x080yȝS}04\x1a\x03qX<= USD 0"
    doc = Document(
        project_id=project.id,
        filename="AI_Pricing_Velocity.pdf",
        file_type="pdf",
        file_size=2048,
        s3_key="tests/AI_Pricing_Velocity.pdf",
        parse_status="completed",
        extracted_data={"text": noisy_text},
    )
    db_session.add(doc)
    db_session.commit()

    payload = {"message": "Need price for 2 VMs"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "I could not find pricing in the catalog or uploaded file extracts" in text
    assert resp.json()["confidence"] == "low"
    assert resp.json().get("pricing_result") is None
    assert resp.json()["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert "pricing_response:no_grounded_match" in resp.json()["agent_trace"]


def test_project_chat_pricing_agent_mixed_catalog_then_document(client, db_session, test_user, auth_headers):
    project = Project(name="MixedSourceProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Mixed source", level=1)
    db_session.add(category)
    db_session.flush()

    catalog_item = PricingItem(
        category_id=category.id,
        sku="CAT-SKU-001",
        name="Catalog Server",
        description="Catalog-resolved server",
        vendor="Azure",
        price=90,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(catalog_item)
    db_session.commit()
    db_session.refresh(project)

    doc = Document(
        project_id=project.id,
        filename="mixed_pricing.txt",
        file_type="txt",
        file_size=128,
        s3_key="tests/mixed_pricing.txt",
        parse_status="completed",
        extracted_data={
            "pricing_items": [
                {
                    "sku": "DOC-SKU-002",
                    "name": "Document DB",
                    "unit_price": 110,
                    "currency": "USD",
                }
            ]
        },
    )
    db_session.add(doc)
    db_session.commit()

    payload = {"message": "calculate 2 * CAT-SKU-001 and 3 * DOC-SKU-002"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    text = resp.json()["response"]
    assert "2 * 0.00M = 0.00M USD [catalog]" in text
    assert "3 * 0.00M = 0.00M USD [document]" in text
    assert "Grand total: 0.00M USD" in text
    assert resp.json()["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert "tool:catalog_lookup:start" in resp.json()["agent_trace"]
    assert "tool:document_lookup:start" in resp.json()["agent_trace"]
    assert resp.json()["confidence"] == "low"


def test_project_chat_pricing_agent_reports_unresolved_non_sku_quantified_items(
    client,
    db_session,
    test_user,
    auth_headers,
):
    project = Project(name="MixedUnresolvedProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Unresolved non-SKU", level=1)
    db_session.add(category)
    db_session.flush()

    catalog_item = PricingItem(
        category_id=category.id,
        sku="HW-HPE-380-SG",
        name="HPE Server",
        description="Known catalog SKU",
        vendor="HPE",
        price=250,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(catalog_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "2 * servers, 3 * HW-HPE-380-SG, 5 * AWS EC2"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    data = resp.json()
    text = data["response"]
    assert "3 * 0.00M = 0.00M USD [catalog]" in text
    assert "Grand total: 0.00M USD" in text
    assert "Unresolved non-SKU request(s):" in text
    assert "2 * servers" in text
    assert "5 * AWS EC2" in text
    assert "catalog check = no exact SKU match" in text
    assert "uploaded document check = no extracted unit price match" in text
    assert "other-source estimation = skipped to avoid hallucination" in text
    assert data["confidence"] == "low"
    assert data["fallback_used"] is True
    assert data["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert "planner:unresolved_non_sku_quantified=2" in data["agent_trace"]


def test_project_chat_pricing_agent_reports_unresolved_non_sku_without_star_syntax(
    client,
    db_session,
    test_user,
    auth_headers,
):
    project = Project(name="MixedUnresolvedNoStarProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="Unresolved non-SKU no-star", level=1)
    db_session.add(category)
    db_session.flush()

    catalog_item = PricingItem(
        category_id=category.id,
        sku="HW-HPE-380-SG",
        name="HPE Server",
        description="Known catalog SKU",
        vendor="HPE",
        price=250,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(catalog_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "2 servers, 3 HW-HPE-380-SG, 5 AWS EC2"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    data = resp.json()
    text = data["response"]
    assert "2 * 0.00M = 0.00M USD [catalog]" in text
    assert "Grand total: 0.00M USD" in text
    assert "Unresolved non-SKU request(s):" in text
    assert "2 * servers" in text
    assert "5 * AWS EC2" in text
    assert "catalog check = no exact SKU match" in text
    assert "uploaded document check = no extracted unit price match" in text
    assert "other-source estimation = skipped to avoid hallucination" in text
    assert data["confidence"] == "low"
    assert data["fallback_used"] is True
    assert "planner:unresolved_non_sku_quantified=2" in data["agent_trace"]


def test_project_chat_pricing_agent_named_mixed_request_overall_answer(
    client,
    db_session,
    test_user,
    auth_headers,
):
    project = Project(name="NamedMixedRequestProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Servers", description="Named mixed request", level=1)
    db_session.add(category)
    db_session.flush()

    catalog_item = PricingItem(
        category_id=category.id,
        sku="HW-DL-750-SG",
        name="Dell PowerEdge R750 Server",
        description="Catalog server",
        vendor="Dell",
        price=16000,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(catalog_item)
    db_session.commit()
    db_session.refresh(project)

    payload = {"message": "please give me quotation for 2 * VMs, 2 * Dell PowerEdge R750 Server, 3 * AWS EC2"}
    resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
    assert resp.status_code == 200

    data = resp.json()
    text = data["response"]

    assert "Grounded pricing calculation summary:" in text
    assert "2 * 0.02M = 0.03M USD [catalog]" in text
    assert "Grand total: 0.03M USD" in text
    assert "Unresolved non-SKU request(s):" in text
    assert "2 * VMs" in text
    assert "3 * AWS EC2" in text
    assert "catalog check = no exact SKU match" in text
    assert "uploaded document check = no extracted unit price match" in text
    assert "other-source estimation = skipped to avoid hallucination" in text

    assert data["agent_mode"] == "tool_orchestrated_pricing_agent"
    assert data["fallback_used"] is True
    assert data["confidence"] == "low"
    assert "planner:no_explicit_sku_items" in data["agent_trace"]
    assert "planner:quantified_items:3" in data["agent_trace"]
    assert "tool:catalog_lookup:start" in data["agent_trace"]


def test_project_chat_llm_planner_fallback_to_deterministic(client, db_session, test_user, auth_headers):
    project = Project(name="LlmFallbackProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="LLM fallback", level=1)
    db_session.add(category)
    db_session.flush()

    sku_item = PricingItem(
        category_id=category.id,
        sku="LLM-FALLBACK-001",
        name="Fallback VM",
        description="Deterministic fallback item",
        vendor="Azure",
        price=130,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(sku_item)
    db_session.commit()
    db_session.refresh(project)

    original_engine = config.settings.CHAT_AGENT_ENGINE
    try:
        config.settings.CHAT_AGENT_ENGINE = "llm"

        from app.services.chat_service import chat_service

        original_planner = chat_service._llm_plan_pricing_actions
        chat_service._llm_plan_pricing_actions = lambda **kwargs: None

        payload = {"message": "calculate price for 2 * sku LLM-FALLBACK-001"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        text = resp.json()["response"]
        assert "2 * 0.00M = 0.00M USD [catalog]" in text
        assert "Grounded pricing calculation summary:" in text
        assert "planner:llm:attempt" in resp.json()["agent_trace"]
        assert "planner:llm:fallback_to_deterministic" in resp.json()["agent_trace"]
        assert resp.json()["confidence"] == "high"
    finally:
        config.settings.CHAT_AGENT_ENGINE = original_engine
        chat_service._llm_plan_pricing_actions = original_planner


def test_project_chat_llm_planner_ignores_non_explicit_sku_actions(
    client,
    db_session,
    test_user,
    auth_headers,
):
    project = Project(name="LlmExplicitOnlyProject", customer_name="X", owner_id=test_user.id)
    db_session.add(project)

    category = PricingCategory(name="Compute", description="LLM explicit-only", level=1)
    db_session.add(category)
    db_session.flush()

    explicit_item = PricingItem(
        category_id=category.id,
        sku="HW-HPE-380-SG",
        name="HPE Server",
        description="Explicit SKU",
        vendor="HPE",
        price=250,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    non_explicit_item = PricingItem(
        category_id=category.id,
        sku="AZ-EC2-MAPPED-001",
        name="Mapped VM",
        description="Should not be planner-mapped from descriptor",
        vendor="Cloud",
        price=999,
        currency="USD",
        cost_type=CostTypeEnum.CLOUD,
        unit="each",
        is_active=True,
    )
    db_session.add(explicit_item)
    db_session.add(non_explicit_item)
    db_session.commit()
    db_session.refresh(project)

    original_engine = config.settings.CHAT_AGENT_ENGINE
    try:
        config.settings.CHAT_AGENT_ENGINE = "llm"

        from app.services.chat_service import chat_service

        original_invoke = chat_service._invoke_llm_prompt
        chat_service._invoke_llm_prompt = lambda prompt, **kwargs: (
            '{"actions": ['
            '{"sku": "HW-HPE-380-SG", "quantity": 3}, '
            '{"sku": "AZ-EC2-MAPPED-001", "quantity": 5}'
            ']}'
        )

        payload = {"message": "2 * servers, 3 * HW-HPE-380-SG, 5 * AWS EC2"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        text = data["response"]
        assert "3 * 0.00M = 0.00M USD [catalog]" in text
        assert "999.00" not in text
        assert "Unresolved non-SKU request(s):" in text
        assert "2 * servers" in text
        assert "5 * AWS EC2" in text
        assert "planner:llm:attempt" in data["agent_trace"]
        assert "planner:llm:actions=1" in data["agent_trace"]
    finally:
        config.settings.CHAT_AGENT_ENGINE = original_engine
        chat_service._invoke_llm_prompt = original_invoke


def test_project_chat_common_route_uses_local_llm(
    client,
    db_session,
    test_user,
    auth_headers,
):
    original_chat_mode = config.settings.CHAT_MODE
    original_engine = config.settings.CHAT_AGENT_ENGINE
    original_skills = config.settings.CHAT_LOCAL_SKILLS

    config.settings.CHAT_MODE = "local"
    config.settings.CHAT_AGENT_ENGINE = "llm"
    config.settings.CHAT_LOCAL_SKILLS = "echo=app.local_skills.echo_skill"

    try:
        from app.services.chat_service import chat_service

        original_decision = chat_service._llm_agent_decision
        original_invoke = chat_service._invoke_llm_prompt
        chat_service._llm_agent_decision = lambda **kwargs: None
        chat_service._invoke_llm_prompt = lambda _prompt, **kwargs: "COMMON-LLM-ANSWER"

        project = Project(name="CommonRouteProject", customer_name="X", owner_id=test_user.id)
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        payload = {"message": "What is the onboarding process?"}
        resp = client.post(f"/api/v1/projects/{project.id}/chat", json=payload, headers=auth_headers)
        assert resp.status_code == 200

        data = resp.json()
        assert data["response"] == "COMMON-LLM-ANSWER"
        assert data["agent_mode"] == "llm_common_agent"
        assert "agent_route:common" in data["agent_trace"]
    finally:
        chat_service._llm_agent_decision = original_decision
        chat_service._invoke_llm_prompt = original_invoke
        config.settings.CHAT_MODE = original_chat_mode
        config.settings.CHAT_AGENT_ENGINE = original_engine
        config.settings.CHAT_LOCAL_SKILLS = original_skills
