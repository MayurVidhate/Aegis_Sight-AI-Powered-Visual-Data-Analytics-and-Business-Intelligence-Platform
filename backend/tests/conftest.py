from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.deps import set_detector
from app.main import app
from app.services.storage import get_or_create_settings, seed_rules
from tests.fakes import FakeDetector


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(engine)
    session = TestingSession()
    get_or_create_settings(session)
    seed_rules(session)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def fake_detector() -> FakeDetector:
    detector = FakeDetector()
    set_detector(detector)
    app.state.detector = detector
    return detector


@pytest.fixture()
def client(
    db_session: Session, fake_detector: FakeDetector, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    TestingSession = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, future=True)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.database.SessionLocal", TestingSession)
    monkeypatch.setattr("app.services.pipeline.SessionLocal", TestingSession)
    monkeypatch.setattr("app.routers.documents.SessionLocal", TestingSession)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
