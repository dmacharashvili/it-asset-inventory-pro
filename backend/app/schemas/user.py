"""User, auth and department schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel

Role = Literal["staff", "manager", "admin"]


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=72)


class UserCreate(UserRegister):
    """Admin creates a user and can pick the role."""

    role: Role = "staff"
    department_id: int | None = None


class UserUpdateMe(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: int | None = None


class PasswordChange(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=72)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    department_id: int | None
    created_at: datetime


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
