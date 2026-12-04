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


@pytest.fixture(autouse=True)
def isolate_chroma_store(tmp_path: Path):
    """
    Ensures every test runs against an isolated temporary ChromaDB directory,
    preventing any test from reading or modifying production ChromaDB.
    """
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    from app.services.vector_store import reset_chroma_client, set_chroma_client

    chroma_tmp = tmp_path / "test_isolated_chroma_global"
    chroma_tmp.mkdir(parents=True, exist_ok=True)
    test_client = chromadb.PersistentClient(
        path=str(chroma_tmp),
        settings=ChromaSettings(
            anonymized_telemetry=False,
            allow_reset=True,
        ),
    )
    set_chroma_client(test_client)
    try:
        yield test_client
    finally:
        reset_chroma_client()


@pytest.fixture(autouse=True)
def isolate_documents_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Ensures every test runs against an isolated temporary documents directory,
    preventing any test from writing uploaded document files into backend/data/documents.
    """
    docs_tmp = tmp_path / "test_isolated_documents"
    docs_tmp.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.config.DOCUMENTS_DIR", docs_tmp)
    monkeypatch.setattr("app.services.documents.DOCUMENTS_DIR", docs_tmp)
    return docs_tmp


def seed_test_safety_documents(session: Session) -> None:
    """
    Seeds baseline safety documents and chunks into the isolated test database
    by querying the production reference database in strict read-only mode.
    """
    import sqlite3
    from app.models import DocumentChunk, SafetyDocument

    prod_db_path = Path(__file__).resolve().parent.parent / "data" / "app.db"
    if not prod_db_path.exists():
        return
    conn = sqlite3.connect(f"file:{prod_db_path.as_posix()}?mode=ro", uri=True)
    c = conn.cursor()
    docs = c.execute(
        "SELECT id, owner_id, original_filename, stored_path, status, file_ext, sha256 FROM safety_documents"
    ).fetchall()
    chunks = c.execute(
        "SELECT id, document_id, chunk_index, page_number, text FROM document_chunks"
    ).fetchall()
    conn.close()

    for d in docs:
        doc = SafetyDocument(
            id=d[0],
            owner_id=d[1],
            original_filename=d[2],
            stored_path=d[3],
            status=d[4],
            file_ext=d[5],
            sha256=d[6],
        )
        session.add(doc)
    for ch in chunks:
        chunk = DocumentChunk(
            id=ch[0],
            document_id=ch[1],
            chunk_index=ch[2],
            page_number=ch[3],
            text=ch[4],
        )
        session.add(chunk)
    session.commit()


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
    seed_test_safety_documents(session)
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
    monkeypatch.setattr("app.services.agent.nodes.SessionLocal", TestingSession)
    monkeypatch.setattr("app.services.agent.evaluation.SessionLocal", TestingSession)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()

@pytest.fixture()
def authenticated_client(client: TestClient, db_session: Session) -> TestClient:
    from app.models import User
    from app.security import create_access_token, hash_password

    admin = db_session.query(User).filter_by(id=1).first()
    if not admin:
        admin = User(
            id=1,
            email="admin@test.local",
            full_name="Test Administrator",
            password_hash=hash_password("TestAdmin123!"),
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    token = create_access_token(admin.id, admin.email)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client
