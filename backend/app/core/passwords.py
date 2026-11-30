"""Password policy (min 9 chars, 1 uppercase, 1 number, 1 symbol) and temp passwords."""
import re
import secrets
import string

MIN_LENGTH = 9
POLICY_TEXT = "At least 9 characters, with one uppercase letter, one number and one symbol."


def password_problems(password: str) -> list[str]:
    """Return a list of unmet rules (empty list = password is OK)."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"at least {MIN_LENGTH} characters")
    if not re.search(r"[A-Z]", password):
        problems.append("one uppercase letter")
    if not re.search(r"\d", password):
        problems.append("one number")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("one symbol")
    if len(password.encode("utf-8")) > 72:  # bcrypt limit
        problems.append("at most 72 bytes")
    return problems


def validate_password(password: str) -> str:
    """Pydantic-friendly validator: raises ValueError with a readable message."""
    problems = password_problems(password)
    if problems:
        raise ValueError("Password needs " + ", ".join(problems))
    return password


def generate_temp_password(length: int = 12) -> str:
    """Random password that always satisfies the policy."""
    alphabet = string.ascii_letters + string.digits + "!@#$%&*?"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if not password_problems(pw):
            return pw
