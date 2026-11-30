"""/auth - register, login, refresh, me."""
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (create_token, decode_token, get_current_active_user,
                               hash_password, verify_password)
from app.database import get_db
from app.debug import debug_print
from app.logging_config import logger
from app.models import User
from app.schemas.user import PasswordChange, RefreshIn, Token, UserOut, UserRegister, UserUpdateMe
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
    return {"allow_self_register": settings.ALLOW_SELF_REGISTER}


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


@router.post("/login", response_model=Token)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Login with email (username field) + password -> JWT access + refresh tokens."""
    ip = request.client.host if request.client else "?"
    _check_rate_limit(ip)
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not verify_password(form.password, user.hashed_password):
        _failed[ip].append(time.time())
        logger.warning("Failed login for %s from %s", form.username, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is blocked")
    _failed.pop(ip, None)
    debug_print("login ok", email=user.email, role=user.role)
    return _tokens(user)


@router.post("/refresh", response_model=Token)
def refresh(data: RefreshIn, db: Session = Depends(get_db)):
    """Exchange a refresh token for new tokens."""
    payload = decode_token(data.refresh_token, expected_type="refresh")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not available")
    return _tokens(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_active_user)):
    """Current user info."""
    return user


@router.patch("/me", response_model=UserOut)
def update_me(data: UserUpdateMe, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Update own name / department."""
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    db.commit()
    return user


@router.patch("/me/password", status_code=204)
def change_password(data: PasswordChange, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    """Change own password."""
    if not verify_password(data.old_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Old password is wrong")
    user.hashed_password = hash_password(data.new_password)
    log_action(db, user.id, "password", "user", user.id)
    db.commit()
