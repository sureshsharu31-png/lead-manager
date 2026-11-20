"""Lead CRUD, search/filter, sorting, pagination and status counts.

Every query is scoped by user_id so users only ever see their own leads.
"""
from flask import Blueprint, jsonify, request

from .auth import current_user_id, json_body, login_required
from .db import get_db
from .errors import ApiError
from .validation import SOURCES, STATUSES, validate_lead

bp = Blueprint("leads", __name__, url_prefix="/api")

# Whitelist: sort keys from the client are mapped, never interpolated directly.
SORT_COLUMNS = {
    "name": "name COLLATE NOCASE",
    "company": "company COLLATE NOCASE",
    "status": "status",
    "source": "source",
    "created_at": "created_at",
}
DEFAULT_PER_PAGE = 10
MAX_PER_PAGE = 100

LEAD_FIELDS = "id, name, email, phone, company, source, status, created_at, updated_at"


def _int_arg(name: str, default: int, minimum: int = 1, maximum: int | None = None) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(f"'{name}' must be an integer.", 400)
    value = max(value, minimum)
    return min(value, maximum) if maximum else value


def _like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _get_owned_lead(lead_id: int):
    row = get_db().execute(
        f"SELECT {LEAD_FIELDS} FROM leads WHERE id = ? AND user_id = ?",
        (lead_id, current_user_id()),
    ).fetchone()
    if row is None:
        raise ApiError("Lead not found.", 404)
    return row


@bp.get("/meta")
def meta():
    """Dropdown options, so the frontend doesn't duplicate them."""
    return jsonify({"statuses": STATUSES, "sources": SOURCES})


@bp.get("/leads")
@login_required
def list_leads():
    status = request.args.get("status", "").strip()
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "created_at")
    order = request.args.get("order", "desc").lower()
    page = _int_arg("page", 1)
    per_page = _int_arg("per_page", DEFAULT_PER_PAGE, maximum=MAX_PER_PAGE)

    if status and status not in STATUSES:
        raise ApiError("Invalid status filter.", 400)
    if sort not in SORT_COLUMNS:
        raise ApiError(f"'sort' must be one of: {', '.join(SORT_COLUMNS)}.", 400)
    if order not in ("asc", "desc"):
        raise ApiError("'order' must be 'asc' or 'desc'.", 400)

    where, params = ["user_id = ?"], [current_user_id()]
    if status:
        where.append("status = ?")
        params.append(status)
    if q:
        where.append("(name LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\' OR company LIKE ? ESCAPE '\\')")
        params += [_like_pattern(q)] * 3
    where_sql = " AND ".join(where)

    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM leads WHERE {where_sql}", params).fetchone()[0]
    pages = max(1, -(-total // per_page))
    page = min(page, pages)

    # id as a tie-breaker keeps pagination stable when sort values repeat.
    rows = db.execute(
        f"SELECT {LEAD_FIELDS} FROM leads WHERE {where_sql} "
        f"ORDER BY {SORT_COLUMNS[sort]} {order.upper()}, id {order.upper()} LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()

    return jsonify({
        "items": [dict(r) for r in rows],
        "total": total, "page": page, "per_page": per_page, "pages": pages,
    })


@bp.get("/leads/stats")
@login_required
def stats():
    rows = get_db().execute(
        "SELECT status, COUNT(*) AS n FROM leads WHERE user_id = ? GROUP BY status",
        (current_user_id(),),
    ).fetchall()
    by_status = {s: 0 for s in STATUSES}
    by_status.update({r["status"]: r["n"] for r in rows})
    return jsonify({"total": sum(by_status.values()), "by_status": by_status})


@bp.post("/leads")
@login_required
def create_lead():
    clean, errors = validate_lead(json_body())
    if errors:
        raise ApiError("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    cur = db.execute(
        "INSERT INTO leads (user_id, name, email, phone, company, source, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (current_user_id(), clean["name"], clean["email"], clean["phone"],
         clean["company"], clean["source"], clean["status"]),
    )
    db.commit()
    return jsonify(dict(_get_owned_lead(cur.lastrowid))), 201


@bp.get("/leads/<int:lead_id>")
@login_required
def get_lead(lead_id):
    return jsonify(dict(_get_owned_lead(lead_id)))


@bp.put("/leads/<int:lead_id>")
@login_required
def update_lead(lead_id):
    _get_owned_lead(lead_id)
    clean, errors = validate_lead(json_body())
    if errors:
        raise ApiError("Please fix the highlighted fields.", 422, errors)
    db = get_db()
    db.execute(
        "UPDATE leads SET name = ?, email = ?, phone = ?, company = ?, source = ?, status = ?, "
        "updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
        (clean["name"], clean["email"], clean["phone"], clean["company"],
         clean["source"], clean["status"], lead_id, current_user_id()),
    )
    db.commit()
    return jsonify(dict(_get_owned_lead(lead_id)))


@bp.delete("/leads/<int:lead_id>")
@login_required
def delete_lead(lead_id):
    _get_owned_lead(lead_id)
    db = get_db()
    db.execute("DELETE FROM leads WHERE id = ? AND user_id = ?", (lead_id, current_user_id()))
    db.commit()
    return "", 204
