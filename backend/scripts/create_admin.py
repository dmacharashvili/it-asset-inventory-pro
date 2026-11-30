"""Create the first Global Administrator from ADMIN_* values in .env.

Usage (from backend folder):  python -m scripts.create_admin
"""
from sqlalchemy import select

from app.config import settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User


def main() -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == settings.ADMIN_EMAIL.lower()))
        if user:
            print(f"Admin already exists: {user.email} (role={user.role})")
            return
        db.add(User(email=settings.ADMIN_EMAIL.lower(), full_name=settings.ADMIN_NAME,
                    hashed_password=hash_password(settings.ADMIN_PASSWORD), role="admin"))
        db.commit()
        print(f"Admin created: {settings.ADMIN_EMAIL}  (change the password after first login!)")


if __name__ == "__main__":
    main()
