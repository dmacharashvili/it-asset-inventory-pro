"""Identity source: LDAP / Active Directory.

- authenticate(): checks a directory user's password by binding with their DN
- test_connection(): service-account bind + count of matching users
- sync_users(): creates / updates / deactivates local accounts from the directory

Settings come from .env (LDAP_*). Passwords of directory users are NEVER stored locally.
"""
from datetime import datetime, timezone

from ldap3 import ALL, SUBTREE, Connection, Server
from ldap3.core.exceptions import LDAPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.debug import debug_print, trace
from app.logging_config import logger
from app.models import Department, User
from app.services.audit_service import log_action

LDAP_PASSWORD_MARK = "!ldap"  # stored instead of a hash: local password login impossible


class LDAPError(Exception):
    """Readable LDAP problem (shown to the admin)."""


def _connect(user: str, password: str) -> Connection:
    """Open a bound connection. Separate function so tests can replace it with a mock server."""
    server = Server(settings.LDAP_SERVER, get_info=ALL, connect_timeout=5)
    return Connection(server, user=user, password=password, auto_bind=True, receive_timeout=10)


def _first(entry, attr: str) -> str | None:
    """First value of an attribute, or None."""
    if not attr or attr not in entry["attributes"]:
        return None
    value = entry["attributes"][attr]
    if isinstance(value, list):
        value = value[0] if value else None
    return str(value).strip() if value else None


def _role_for(groups: list[str]) -> str:
    """Group membership -> application role."""
    groups_lower = [g.lower() for g in groups]
    if settings.LDAP_ADMIN_GROUP_DN and settings.LDAP_ADMIN_GROUP_DN.lower() in groups_lower:
        return "admin"
    if settings.LDAP_MANAGER_GROUP_DN and settings.LDAP_MANAGER_GROUP_DN.lower() in groups_lower:
        return "manager"
    return settings.LDAP_DEFAULT_ROLE


def authenticate(user_dn: str | None, password: str) -> bool:
    """True if the directory accepts this DN + password."""
    if not settings.LDAP_ENABLED or not user_dn or not password:
        return False
    try:
        conn = _connect(user_dn, password)
        conn.unbind()
        debug_print("ldap bind ok", dn=user_dn)
        return True
    except LDAPException as e:
        debug_print("ldap bind failed", dn=user_dn, error=str(e))
        return False


def _search(conn: Connection) -> list[dict]:
    attrs = [a for a in (settings.LDAP_ATTR_EMAIL, settings.LDAP_ATTR_NAME,
                         settings.LDAP_ATTR_DEPARTMENT, "memberOf") if a]
    conn.search(settings.LDAP_BASE_DN, settings.LDAP_USER_FILTER, SUBTREE, attributes=attrs)
    return [e for e in conn.response if e.get("type") == "searchResEntry"]


def test_connection() -> dict:
    """Service-account bind and user count. Raises LDAPError with a readable message."""
    if not settings.LDAP_ENABLED:
        raise LDAPError("LDAP is disabled (set LDAP_ENABLED=true in .env)")
    try:
        conn = _connect(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)
        entries = _search(conn)
        conn.unbind()
    except LDAPException as e:
        raise LDAPError(f"LDAP connection failed: {e}") from e
    return {"ok": True, "server": settings.LDAP_SERVER, "users_found": len(entries)}


@trace
def sync_users(db: Session, actor_id: int | None = None, dry_run: bool = False) -> dict:
    """Mirror directory users into the local user table.

    new in directory        -> create (auth_source=ldap, no local password)
    existing directory user -> update name / department / role / DN, re-activate
    gone from directory     -> deactivate
    local account same mail -> skipped (never taken over)
    """
    if not settings.LDAP_ENABLED:
        raise LDAPError("LDAP is disabled (set LDAP_ENABLED=true in .env)")
    try:
        conn = _connect(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)
        entries = _search(conn)
        conn.unbind()
    except LDAPException as e:
        raise LDAPError(f"LDAP connection failed: {e}") from e

    result = {"created": [], "updated": [], "skipped": [], "deactivated": [], "errors": [], "dry_run": dry_run}
    seen: set[str] = set()

    for entry in entries:
        email = (_first(entry, settings.LDAP_ATTR_EMAIL) or "").lower()
        if not email:
            result["errors"].append({"dn": entry["dn"], "reason": "no email attribute"})
            continue
        seen.add(email)
        name = _first(entry, settings.LDAP_ATTR_NAME) or email.split("@")[0]
        groups = entry["attributes"].get("memberOf", []) or []
        role = _role_for(groups if isinstance(groups, list) else [groups])
        dep_name = _first(entry, settings.LDAP_ATTR_DEPARTMENT)

        dep_id = None
        if dep_name:
            dep = db.scalar(select(Department).where(Department.name == dep_name))
            if not dep and not dry_run:
                dep = Department(name=dep_name)
                db.add(dep)
                db.flush()
            dep_id = dep.id if dep else None

        user = db.scalar(select(User).where(User.email == email))
        if user and user.auth_source != "ldap":
            result["skipped"].append({"email": email, "reason": "local account with same email exists"})
            continue
        if not user:
            result["created"].append({"email": email, "full_name": name, "role": role})
            if not dry_run:
                db.add(User(email=email, full_name=name, role=role, department_id=dep_id,
                            auth_source="ldap", ldap_dn=entry["dn"], hashed_password=LDAP_PASSWORD_MARK))
            continue
        changes = {}
        for field, value in (("full_name", name), ("role", role), ("department_id", dep_id),
                             ("ldap_dn", entry["dn"]), ("is_active", True)):
            if getattr(user, field) != value:
                changes[field] = value
        if changes:
            result["updated"].append({"email": email, "changes": sorted(changes)})
            if not dry_run:
                if "role" in changes or "is_active" in changes:
                    user.revoke_sessions()
                for field, value in changes.items():
                    setattr(user, field, value)

    for user in db.scalars(select(User).where(User.auth_source == "ldap", User.is_active.is_(True))):
        if user.email not in seen:
            result["deactivated"].append({"email": user.email})
            if not dry_run:
                user.is_active = False
                user.revoke_sessions()

    if not dry_run:
        summary = {k: len(v) for k, v in result.items() if isinstance(v, list)}
        summary["at"] = datetime.now(timezone.utc).isoformat()
        log_action(db, actor_id, "sync", "ldap", None, summary)
        db.commit()
    logger.info("LDAP sync%s: %s", " (dry run)" if dry_run else "",
                {k: len(v) for k, v in result.items() if isinstance(v, list)})
    return result
