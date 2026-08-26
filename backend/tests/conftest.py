import os
import tempfile
from pathlib import Path

os.environ["DATABASE_URL_OVERRIDE"] = "sqlite+pysqlite:///:memory:"
os.environ["UPLOAD_DIR"] = str(Path(tempfile.gettempdir()) / "taxmate-tests-uploads")
os.environ["JWT_SECRET"] = "test-secret-that-is-longer-than-thirty-two-characters"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app

engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_db():
    db = TestingSession()
    try: yield db
    finally: db.close()


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as value: yield value
    app.dependency_overrides.clear()

@pytest.fixture
def db():
    value=TestingSession()
    try: yield value
    finally: value.close()


@pytest.fixture
def auth(client):
    payload = {"full_name": "Demo Employee", "email": "demo@example.com", "password": "StrongPass123"}
    client.post("/api/auth/register", json=payload)
    tokens = client.post("/api/auth/login", json={"email": payload["email"], "password": payload["password"]}).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}, tokens
