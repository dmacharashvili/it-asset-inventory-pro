"""User, auth, department and identity-source schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.passwords import validate_password
from app.schemas.common import ORMModel

Role = Literal["staff", "manager", "admin"]


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(max_length=72)

    _pw = field_validator("password")(validate_password)


class UserCreate(BaseModel):
    """Admin creates a user. Empty password -> a temporary one is generated."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str | None = Field(default=None, max_length=72)
    role: Role = "staff"
    department_id: int | None = None
    location_id: int | None = None

    @field_validator("password")
    @classmethod
    def _pw(cls, v):
        return validate_password(v) if v else v


class UserUpdate(BaseModel):
    """Admin edits profile data of a user."""

    full_name: str = Field(min_length=2, max_length=150)
    department_id: int | None = None
    location_id: int | None = None


class UserUpdateMe(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: int | None = None
    location_id: int | None = None


class PasswordChange(BaseModel):
    old_password: str
    new_password: str = Field(max_length=72)

    _pw = field_validator("new_password")(validate_password)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    department_id: int | None
    location_id: int | None
    auth_source: str
    must_change_password: bool
    last_login_at: datetime | None
    locked_until: datetime | None
    created_at: datetime


class UserCreated(UserOut):
    """Returned once after creation / reset: includes the temporary password."""

    temp_password: str | None = None


class RoleUpdate(BaseModel):
    role: Role


class StatusUpdate(BaseModel):
    is_active: bool


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class RefreshIn(BaseModel):
    refresh_token: str


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    is_active: bool = True


class DepartmentOut(ORMModel):
    id: int
    name: str
    is_active: bool


class ImportResult(BaseModel):
    """CSV import / LDAP sync summary."""

    created: list[dict] = []
    updated: list[dict] = []
    skipped: list[dict] = []
    deactivated: list[dict] = []
    errors: list[dict] = []
    dry_run: bool = False
