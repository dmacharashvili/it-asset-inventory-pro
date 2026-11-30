"""Password hashing, JWT tokens and role-based dependencies."""
from datetime import datetime, timedelta, timezone

import secrets

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.debug import debug_print
from app.models import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

ROLE_LEVEL = {"staff": 1, "manager": 2, "admin": 3}


# ---------- passwords ----------
def hash_password(password: str) -> str:
    """Return bcrypt hash. Plain passwords are never stored."""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Check a plain password against its hash ("!..." = no local password, e.g. LDAP user)."""
    if not hashed or hashed.startswith("!"):
        return False
    return pwd_context.verify(plain, hashed)


# ---------- JWT ----------
def create_token(user: User, token_type: str = "access") -> str:
    """Create JWT with sub (user id), role, type and exp."""
    if token_type == "access":
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    else:
        expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(user.id), "role": user.role, "type": token_type, "exp": expire,
        "ver": user.token_version or 0,          # must match user.token_version, else token is revoked
        "jti": secrets.token_hex(8),             # unique token id
    }
    debug_print("token created", user_id=user.id, role=user.role, type=token_type)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> dict:
    """Decode and validate JWT; raise 401 if invalid."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})
    if payload.get("type") != expected_type:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong token type")
    return payload


# ---------- dependencies ----------
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """Read user from the Bearer token."""
    payload = decode_token(token)
    user = db.get(User, int(payload["sub"]))
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    if payload.get("ver", 0) != (user.token_version or 0):
        debug_print("revoked token rejected", user=user.email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    return user


# while a password change is required, only these paths are allowed
PASSWORD_CHANGE_PATHS = ("/api/v1/auth/me", "/api/v1/auth/me/password", "/api/v1/auth/logout")


def get_current_active_user(request: Request, user: User = Depends(get_current_user)) -> User:
    """Reject blocked users and force first-login password change."""
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is blocked")
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return user


def _require(min_role: str):
    """Build a dependency that requires at least `min_role`."""

    def checker(user: User = Depends(get_current_active_user)) -> User:
        if ROLE_LEVEL.get(user.role, 0) < ROLE_LEVEL[min_role]:
            debug_print("access denied", user=user.email, role=user.role, needed=min_role)
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {min_role} or above")
        return user

    return checker


require_staff_or_above = _require("staff")
require_manager_or_above = _require("manager")
require_admin = _require("admin")


def is_manager(user: User) -> bool:
    """True for manager and admin."""
    return ROLE_LEVEL.get(user.role, 0) >= ROLE_LEVEL["manager"]
