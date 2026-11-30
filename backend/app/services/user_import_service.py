"""Bulk user creation from a CSV file.

Columns (header row required, order free):
    email, full_name, role, department, location, password
- role: staff | manager | admin (default staff)
- department: created if it does not exist yet
- location: must match an existing location name (otherwise left empty, with a warning)
- password: optional; empty -> a temporary password is generated
Imported users must change their password at first login.
"""
import csv
import io

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.passwords import generate_temp_password, password_problems
from app.core.security import hash_password
from app.debug import trace
from app.logging_config import logger
from app.models import Department, Location, User
from app.services.audit_service import log_action

TEMPLATE = (
    "email,full_name,role,department,location,password\n"
    "eka.beridze@vlab.ge,Eka Beridze,staff,Finance,Room 204 - Finance,\n"
    "luka.maisuradze@vlab.ge,Luka Maisuradze,manager,IT,IT Storage,\n"
)
ROLES = {"staff", "manager", "admin"}


@trace
def import_users(db: Session, content: bytes, actor_id: int, dry_run: bool = False) -> dict:
    """Validate every row first; create users only from valid rows."""
    result = {"created": [], "updated": [], "skipped": [], "deactivated": [], "errors": [], "dry_run": dry_run}
    try:
        text = content.decode("utf-8-sig")  # handles Excel's BOM
    except UnicodeDecodeError:
        result["errors"].append({"line": 0, "reason": "File must be UTF-8 CSV"})
        return result

    reader = csv.DictReader(io.StringIO(text))
    headers = {h.strip().lower() for h in (reader.fieldnames or [])}
    if not {"email", "full_name"} <= headers:
        result["errors"].append({"line": 1, "reason": "Header must contain at least: email, full_name"})
        return result

    seen: set[str] = set()
    for line, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        if not any(row.values()):
            continue
        try:
            email = validate_email(row.get("email", ""), check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            result["errors"].append({"line": line, "reason": f"invalid email '{row.get('email', '')}'"})
            continue
        if email in seen:
            result["errors"].append({"line": line, "reason": f"duplicate email in file: {email}"})
            continue
        seen.add(email)
        name = row.get("full_name", "")
        role = (row.get("role") or "staff").lower()
        if len(name) < 2:
            result["errors"].append({"line": line, "reason": "full_name is required"})
            continue
        if role not in ROLES:
            result["errors"].append({"line": line, "reason": f"role must be one of {sorted(ROLES)}"})
            continue
        if db.scalar(select(User).where(User.email == email)):
            result["skipped"].append({"email": email, "reason": "already exists"})
            continue
        password = row.get("password") or ""
        if password and password_problems(password):
            result["errors"].append({"line": line, "reason": "password does not meet policy: "
                                     + ", ".join(password_problems(password))})
            continue

        warning = None
        loc_id = None
        if row.get("location"):
            loc = db.scalar(select(Location).where(Location.name == row["location"]))
            if loc:
                loc_id = loc.id
            else:
                warning = f"location '{row['location']}' not found - left empty"

        temp = password or generate_temp_password()
        entry = {"email": email, "full_name": name, "role": role}
        if not password:
            entry["temp_password"] = temp
        if warning:
            entry["warning"] = warning
        result["created"].append(entry)
        if dry_run:
            continue

        dep_id = None
        if row.get("department"):
            dep = db.scalar(select(Department).where(Department.name == row["department"]))
            if not dep:
                dep = Department(name=row["department"])
                db.add(dep)
                db.flush()
            dep_id = dep.id
        user = User(email=email, full_name=name, role=role, department_id=dep_id, location_id=loc_id,
                    hashed_password=hash_password(temp), must_change_password=True)
        db.add(user)
        db.flush()
        log_action(db, actor_id, "import", "user", user.id, {"role": role})

    if not dry_run:
        db.commit()
    logger.info("CSV import%s: %s created, %s skipped, %s errors", " (dry run)" if dry_run else "",
                len(result["created"]), len(result["skipped"]), len(result["errors"]))
    return result
