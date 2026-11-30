"""User management: manual creation, CSV import, LDAP sync, roles, status, password reset."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.passwords import POLICY_TEXT, generate_temp_password
from app.core.security import hash_password, require_admin, require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import AuditLog, User
from app.schemas.user import (ImportResult, RoleUpdate, StatusUpdate, UserCreate, UserCreated, UserOut,
                              UserUpdate)
from app.services import ldap_service, user_import_service
from app.services.audit_service import log_action

router = APIRouter(tags=["Users & identity"])


# ---------- list ----------
@router.get("/admin/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """All users."""
    return db.scalars(select(User).order_by(User.full_name)).all()


@router.get("/users/lookup", response_model=list[UserOut])
def lookup_users(db: Session = Depends(get_db), _: User = Depends(require_manager_or_above)):
    """Active users for dropdowns (assign asset, request for)."""
    return db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)).all()


# ---------- method 1: manual ----------
@router.post("/admin/users", response_model=UserCreated, status_code=201)
def create_user(data: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Create a local user. No password given -> temporary one returned ONCE; change forced at first login."""
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    temp = data.password or generate_temp_password()
    user = User(email=data.email.lower(), full_name=data.full_name, role=data.role,
                department_id=data.department_id, location_id=data.location_id,
                hashed_password=hash_password(temp), must_change_password=True)
    db.add(user)
    db.flush()
    log_action(db, admin.id, "create", "user", user.id, {"role": user.role, "method": "manual"})
    db.commit()
    out = UserCreated.model_validate(user)
    out.temp_password = None if data.password else temp
    return out


# ---------- method 2: CSV ----------
@router.get("/admin/users/import/template", response_class=PlainTextResponse)
def csv_template(_: User = Depends(require_admin)):
    """Example CSV file for bulk import."""
    return PlainTextResponse(user_import_service.TEMPLATE, media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=users_template.csv"})


@router.post("/admin/users/import", response_model=ImportResult)
async def import_csv(file: UploadFile = File(...), dry_run: bool = Query(False),
                     db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Bulk create users from CSV. dry_run=true only validates."""
    content = await file.read()
    if len(content) > 1_000_000:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 1 MB)")
    return user_import_service.import_users(db, content, admin.id, dry_run)


# ---------- method 3: LDAP ----------
@router.get("/admin/identity-sources")
def identity_sources(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Configured identity sources (secrets hidden) and last LDAP sync."""
    last = db.scalar(select(AuditLog).where(AuditLog.entity == "ldap", AuditLog.action == "sync")
                     .order_by(AuditLog.id.desc()))
    count = lambda src: len(db.scalars(select(User.id).where(User.auth_source == src)).all())  # noqa: E731
    return {
        "local": {"enabled": True, "users": count("local"), "password_policy": POLICY_TEXT,
                  "self_register": settings.ALLOW_SELF_REGISTER},
        "ldap": {
            "enabled": settings.LDAP_ENABLED, "server": settings.LDAP_SERVER, "base_dn": settings.LDAP_BASE_DN,
            "bind_dn": settings.LDAP_BIND_DN, "user_filter": settings.LDAP_USER_FILTER,
            "admin_group": settings.LDAP_ADMIN_GROUP_DN, "manager_group": settings.LDAP_MANAGER_GROUP_DN,
            "default_role": settings.LDAP_DEFAULT_ROLE, "sync_hours": settings.LDAP_SYNC_HOURS,
            "users": count("ldap"), "last_sync": last.details if last else None,
        },
    }


@router.post("/admin/ldap/test")
def ldap_test(_: User = Depends(require_admin)):
    """Bind with the service account and count directory users."""
    try:
        return ldap_service.test_connection()
    except ldap_service.LDAPError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.post("/admin/ldap/sync", response_model=ImportResult)
def ldap_sync(dry_run: bool = Query(False), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Synchronise users from the directory (dry_run=true = preview)."""
    try:
        return ldap_service.sync_users(db, admin.id, dry_run)
    except ldap_service.LDAPError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


# ---------- edit ----------
def _target(db: Session, user_id: int, admin: User, allow_self: bool = False) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id and not allow_self:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role or status")
    return user


@router.put("/admin/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Edit name, department, location."""
    user = _target(db, user_id, admin, allow_self=True)
    for k, v in data.model_dump().items():
        setattr(user, k, v)
    log_action(db, admin.id, "update", "user", user.id)
    db.commit()
    return user


@router.patch("/admin/users/{user_id}/role", response_model=UserOut)
def change_role(user_id: int, data: RoleUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Change role. The user's open sessions end (new rights apply at next sign-in)."""
    user = _target(db, user_id, admin)
    old = user.role
    user.role = data.role
    user.revoke_sessions()
    log_action(db, admin.id, "role", "user", user.id, {"from": old, "to": data.role})
    db.commit()
    debug_print("role changed", user=user.email, old=old, new=data.role)
    return user


@router.patch("/admin/users/{user_id}/status", response_model=UserOut)
def change_status(user_id: int, data: StatusUpdate, db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    """Block / activate. Blocking signs the user out everywhere; activating also clears a lockout."""
    user = _target(db, user_id, admin)
    user.is_active = data.is_active
    if data.is_active:
        user.locked_until, user.failed_logins = None, 0
    else:
        user.revoke_sessions()
    log_action(db, admin.id, "status", "user", user.id, {"is_active": data.is_active})
    db.commit()
    return user


@router.post("/admin/users/{user_id}/reset-password", response_model=UserCreated)
def reset_password(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Generate a temporary password (shown once), unlock, sign out everywhere, force change."""
    user = _target(db, user_id, admin)
    if user.auth_source != "local":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Directory users reset their password in LDAP")
    temp = generate_temp_password()
    user.hashed_password = hash_password(temp)
    user.must_change_password = True
    user.locked_until, user.failed_logins = None, 0
    user.password_changed_at = datetime.now(timezone.utc)
    user.revoke_sessions()
    log_action(db, admin.id, "reset_password", "user", user.id)
    db.commit()
    out = UserCreated.model_validate(user)
    out.temp_password = temp
    return out
