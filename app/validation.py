"""Input validation shared by the API. The frontend mirrors these rules but the
backend is the source of truth."""
import re

STATUSES = ["New", "Contacted", "Qualified", "Lost"]
SOURCES = ["Website", "Referral", "LinkedIn", "Cold Call", "Event", "Advertisement", "Other"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s().-]{5,18}[0-9]$")

MAX_LEN = {"name": 100, "email": 254, "phone": 20, "company": 100}
MIN_PASSWORD = 8


def _text(data: dict, key: str) -> str:
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def validate_lead(data: dict):
    """Return (clean_data, errors). errors maps field name -> message."""
    clean = {k: _text(data, k) for k in ("name", "email", "phone", "company", "source", "status")}
    errors = {}

    for field in ("name", "email"):
        if not clean[field]:
            errors[field] = "This field is required."
    for field, limit in MAX_LEN.items():
        if len(clean[field]) > limit:
            errors.setdefault(field, f"Must be at most {limit} characters.")

    if "email" not in errors and not EMAIL_RE.match(clean["email"]):
        errors["email"] = "Enter a valid email address."
    if clean["phone"] and "phone" not in errors and not PHONE_RE.match(clean["phone"]):
        errors["phone"] = "Enter a valid phone number (digits, spaces, + ( ) - . allowed)."

    if clean["source"] not in SOURCES:
        errors["source"] = "Choose one of: " + ", ".join(SOURCES) + "."
    if not clean["status"]:
        clean["status"] = "New"
    if clean["status"] not in STATUSES:
        errors["status"] = "Choose one of: " + ", ".join(STATUSES) + "."

    return clean, errors


def validate_credentials(data: dict):
    email = _text(data, "email").lower()
    password = data.get("password", "")
    errors = {}
    if not EMAIL_RE.match(email) or len(email) > MAX_LEN["email"]:
        errors["email"] = "Enter a valid email address."
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        errors["password"] = f"Password must be at least {MIN_PASSWORD} characters."
    elif len(password) > 128:
        errors["password"] = "Password must be at most 128 characters."
    return email, password, errors
