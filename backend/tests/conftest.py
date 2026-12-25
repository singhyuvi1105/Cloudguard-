from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Ensure test environment variables before importing app settings
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-only-jwt-secret-key-at-least-32-chars-long"
os.environ["CREDENTIALS_ENCRYPTION_KEY"] = Fernet.generate_key().decode("utf-8")

from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture()
def sqlite_db(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test_cloudguard.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(app)
