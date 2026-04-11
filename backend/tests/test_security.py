"""Tests for security role and permission helpers."""

import pytest
from fastapi import HTTPException, status
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.security import normalize_role, require_role
from app.models import RoleEnum, User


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


def _create_user(db_session, username: str, role: RoleEnum, is_active: bool = True):
    user = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password="hashed",
        role=role,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_normalize_role_handles_enum_and_string():
    assert normalize_role(RoleEnum.ADMIN) == "admin"
    assert normalize_role("RoleEnum.SALES") == "sales"
    assert normalize_role(" finance ") == "finance"


def test_require_role_allows_matching_role(db_session):
    user = _create_user(db_session, "adminuser", RoleEnum.ADMIN)
    checker = require_role("admin")

    result = checker(current_user_id=user.id, db=db_session)

    assert result == user.id


def test_require_role_denies_non_matching_role(db_session):
    user = _create_user(db_session, "salesuser", RoleEnum.SALES)
    checker = require_role("admin")

    with pytest.raises(HTTPException) as exc_info:
        checker(current_user_id=user.id, db=db_session)

    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
    assert exc_info.value.detail == "Insufficient permissions"


def test_require_role_denies_inactive_or_missing_user(db_session):
    inactive_user = _create_user(db_session, "inactiveuser", RoleEnum.ADMIN, is_active=False)
    checker = require_role("admin")

    with pytest.raises(HTTPException) as inactive_exc:
        checker(current_user_id=inactive_user.id, db=db_session)
    assert inactive_exc.value.status_code == status.HTTP_401_UNAUTHORIZED

    with pytest.raises(HTTPException) as missing_exc:
        checker(current_user_id=99999, db=db_session)
    assert missing_exc.value.status_code == status.HTTP_401_UNAUTHORIZED
