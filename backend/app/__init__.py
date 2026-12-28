import os
from flask import Flask
from flask_cors import CORS
from .config import Config
from .extensions import db, migrate, socketio


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    CORS(app, origins=app.config["CORS_ORIGINS"])
    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations"), render_as_batch=True)
    socketio.init_app(app, cors_allowed_origins=app.config["CORS_ORIGINS"])

    from .routes import api
    from . import sockets  # noqa: F401  (registers handlers)
    from .routes_extra import extra
    app.register_blueprint(api)
    app.register_blueprint(extra)
    return app
