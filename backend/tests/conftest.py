import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from sqlalchemy.pool import StaticPool
from app import create_app, ratelimit
from app.extensions import db


@pytest.fixture(scope="session")
def _app():
    # ONE app for the whole test run (Socket.IO is a shared global); fresh tables for every test.
    return create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "TESTING": True,
                       "SQLALCHEMY_ENGINE_OPTIONS": {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}})


@pytest.fixture()
def app(_app):
    with _app.app_context():
        ratelimit.reset()
        db.drop_all()
        db.create_all()
        yield _app
