"""User and Department models."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin

ROLES = ("staff", "manager", "admin")  # Asset Owner, Stock Admin, Global Administrator
AUTH_SOURCES = ("local", "ldap")


class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(150))
    hashed_password: Mapped[str] = mapped_column(String(255))  # bcrypt hash ("!ldap" for directory users)
    role: Mapped[str] = mapped_column(String(20), default="staff")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))

    # identity source
    auth_source: Mapped[str] = mapped_column(String(10), default="local")  # local | ldap
    ldap_dn: Mapped[str | None] = mapped_column(String(255))

    # session security
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # +1 = all sessions revoked
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)

    department: Mapped[Department | None] = relationship()
    location: Mapped["Location | None"] = relationship()  # noqa: F821

    def revoke_sessions(self) -> None:
        """Invalidate every issued token of this user."""
        self.token_version = (self.token_version or 0) + 1
