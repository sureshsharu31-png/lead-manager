"""Lead Manager: Flask app factory."""
import os
import secrets
from datetime import timedelta

from flask import Flask, send_from_directory

from . import auth, leads
from .db import init_db
from .errors import register_error_handlers
from .ratelimit import LoginLimiter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "instance", "leads.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    if not os.environ.get("SECRET_KEY") and not (test_config and "SECRET_KEY" in test_config):
        app.logger.warning("SECRET_KEY not set; using a random key (sessions reset on restart).")

    init_db(app)

    # Initialize login rate limiter
    app.extensions["login_limiter"] = LoginLimiter()

    register_error_handlers(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(leads.bp)

    static_dir = os.path.join(BASE_DIR, "static")

    @app.get("/")
    def index():
        return send_from_directory(static_dir, "index.html")

    @app.get("/static/<path:filename>")
    def static_files(filename):
        return send_from_directory(static_dir, filename)

    return app
