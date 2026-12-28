from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from campusflow.clock import campus_now
from campusflow.db import make_engine
from campusflow.main import create_app
from campusflow.seed import seed_profiles

NOW = datetime(2027, 1, 10, 9, 0)


@pytest.fixture
def migration_config(tmp_path):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["db_path"] = tmp_path / "test.db"
    return config


@pytest.fixture
def app(migration_config):
    command.upgrade(migration_config, "head")
    db_path = migration_config.attributes["db_path"]
    engine = make_engine(db_path)
    try:
        with Session(engine) as session:
            seed_profiles(session)
    finally:
        engine.dispose()
    app = create_app(db_path, demo_identity=True)
    app.dependency_overrides[campus_now] = lambda: NOW
    return app


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client
