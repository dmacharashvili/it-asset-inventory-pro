"""/auth - register, login, refresh, me."""
import time
from datetime import datetime, timedelta, timezone
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (create_token, decode_token, get_current_active_user,
                               hash_password, verify_password)
from app.core.passwords import POLICY_TEXT
from app.database import get_db
from app.debug import debug_print
from app.logging_config import logger
from app.models import User
from app.schemas.user import PasswordChange, RefreshIn, Token, UserOut, UserRegister, UserUpdateMe
from app.services import ldap_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/auth", tags=["Auth"])

# very small in-memory rate limit: 5 failed logins / minute / IP
_failed: dict[str, list[float]] = defaultdict(list)


def _check_rate_limit(ip: str) -> None:
    """Raise 429 after too many failed attempts."""
    now = time.time()
    _failed[ip] = [t for t in _failed[ip] if now - t < 60]
    if len(_failed[ip]) >= 5:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, wait a minute")


def _tokens(user: User) -> Token:
    return Token(access_token=create_token(user, "access"),
                 refresh_token=create_token(user, "refresh"),
                 user=UserOut.model_validate(user))


@router.get("/settings")
def auth_settings():
    """Public info for the login page (e.g. show or hide the Register link)."""
    return {"allow_self_register": settings.ALLOW_SELF_REGISTER,
            "idle_timeout_minutes": settings.IDLE_TIMEOUT_MINUTES,
            "password_policy": POLICY_TEXT,
            "ldap_enabled": settings.LDAP_ENABLED}


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: UserRegister, db: Session = Depends(get_db)):
    """Self-registration. Role is ALWAYS staff."""
    if not settings.ALLOW_SELF_REGISTER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Self-registration is disabled")
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=data.email.lower(), full_name=data.full_name,
                hashed_password=hash_password(data.password), role="staff")
    db.add(user)
    db.flush()
    log_action(db, user.id, "register", "user", user.id)
    db.commit()
    debug_print("user registered", email=user.email, role=user.role)
    return user


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_password(user: User, password: str) -> bool:
    """Local users: bcrypt hash. Directory users: bind to LDAP with their DN."""
    if user.auth_source == "ldap":
        return ldap_service.authenticate(user.ldap_dn, password)
    return verify_password(password, user.hashed_password)


@router.post("/login", response_model=Token)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Login with email (username field) + password -> JWT access + refresh tokens.

    Security: IP rate limit, account lockout after MAX_FAILED_LOGINS wrong passwords,
    audit log of every success / failure.
    """
    ip = request.client.host if request.client else "?"
    _check_rate_limit(ip)
    user = db.scalar(select(User).where(User.email == form.username.lower()))

    if user and user.locked_until and user.locked_until > _now():
        minutes = int((user.locked_until - _now()).total_seconds() // 60) + 1
        raise HTTPException(status.HTTP_423_LOCKED, f"Account locked. Try again in {minutes} min")

    if not user or not _check_password(user, form.password):
        _failed[ip].append(time.time())
        logger.warning("Failed login for %s from %s", form.username, ip)
        if user:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= settings.MAX_FAILED_LOGINS:
                user.locked_until = _now() + timedelta(minutes=settings.LOCKOUT_MINUTES)
                user.failed_logins = 0
                log_action(db, user.id, "locked", "user", user.id, {"ip": ip})
                logger.warning("Account %s locked for %s min", user.email, settings.LOCKOUT_MINUTES)
            else:
                log_action(db, user.id, "login_failed", "user", user.id, {"ip": ip})
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")

    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is blocked")

    user.failed_logins, user.locked_until, user.last_login_at = 0, None, _now()
    log_action(db, user.id, "login", "user", user.id, {"ip": ip})
    db.commit()
    _failed.pop(ip, None)
    debug_print("login ok", email=user.email, role=user.role, source=user.auth_source)
    return _tokens(user)


@router.post("/refresh", response_model=Token)
def refresh(data: RefreshIn, db: Session = Depends(get_db)):
    """Exchange a refresh token for new tokens (rotation). Revoked sessions are refused."""
    payload = decode_token(data.refresh_token, expected_type="refresh")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active or payload.get("ver", 0) != (user.token_version or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    return _tokens(user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Sign out on all devices: every issued token stops working immediately."""
    user.revoke_sessions()
    log_action(db, user.id, "logout", "user", user.id)
    db.commit()
    debug_print("sessions revoked", user=user.email)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_active_user)):
    """Current user info."""
    return user


@router.patch("/me", response_model=UserOut)
def update_me(data: UserUpdateMe, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Update own name / department / location."""
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    db.commit()
    return user


@router.patch("/me/password", response_model=Token)
def change_password(data: PasswordChange, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    """Change own password (policy enforced). Other sessions are signed out; new tokens returned."""
    if user.auth_source != "local":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Directory (LDAP) users change their password in the directory")
    if not verify_password(data.old_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Old password is wrong")
    if data.old_password == data.new_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must differ from the old one")
    user.hashed_password = hash_password(data.new_password)
    user.password_changed_at, user.must_change_password = _now(), False
    user.revoke_sessions()
    log_action(db, user.id, "password", "user", user.id)
    db.commit()
    return _tokens(user)
