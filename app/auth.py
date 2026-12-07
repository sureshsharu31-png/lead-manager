"""Signup / login / logout using signed session cookies."""
import sqlite3
from functools import wraps

from flask import Blueprint,current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .errors import ApiError
from .validation import validate_credentials

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400)
    return data


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            raise ApiError("Authentication required.", 401)
        return view(*args, **kwargs)

    return wrapped


def current_user_id() -> int:
    return session["user_id"]


def _start_session(user) -> None:
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True


@bp.post("/signup")
def signup():
    email, password, errors = validate_credentials(json_body())
    if errors:
        raise ApiError("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email, generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        raise ApiError("Please fix the highlighted fields.", 409,
                       {"email": "An account with this email already exists."})
    _start_session({"id": cur.lastrowid})
    return jsonify({"user": {"id": cur.lastrowid, "email": email}}), 201


@bp.post("/login")
def login():
    data = json_body()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    # Check login rate limit
    limiter = current_app.extensions["login_limiter"]
    key = (request.remote_addr, email)

    if limiter.blocked(key):
        raise ApiError(
            "Too many failed attempts. Try again in 15 minutes.",
            429
        )

    user = get_db().execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    # Same message for unknown email and wrong password.
    if (
        user is None
        or not isinstance(password, str)
        or not check_password_hash(user["password_hash"], password)
    ):
        limiter.record_failure(key)
        raise ApiError("Incorrect email or password.", 401)

    # Successful login resets the failure counter.
    limiter.reset(key)

    _start_session(user)

    return jsonify({
        "user": {
            "id": user["id"],
            "email": user["email"]
        }
    })

@bp.post("/logout")
def logout():
    session.clear()
    return "", 204


@bp.get("/me")
@login_required
def me():
    user = get_db().execute("SELECT id, email FROM users WHERE id = ?", (current_user_id(),)).fetchone()
    if user is None:  # account removed while the cookie was still valid
        session.clear()
        raise ApiError("Authentication required.", 401)
    return jsonify({"user": dict(user)})
