"""
Set a new password for an admin who can't sign in, and sign them out everywhere.

    python scripts/reset_admin_password.py admin@example.com

The password is typed at a prompt, so it never lands in shell history or logs.
"""
import getpass
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.passwords import check_new_password  # noqa: E402
from app.core.security import get_password_hash  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402


def reset_admin_password(email: str) -> None:
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == email, User.role == "admin").first()
        if not admin:
            sys.exit(f"No admin with the email {email}")
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Again: "):
            sys.exit("The two passwords don't match")
        try:
            check_new_password(password, email)
        except ValueError as e:
            sys.exit(str(e))
        admin.password_hash = get_password_hash(password)
        admin.sessions_valid_after = datetime.utcnow()
        db.commit()
        print(f"Password changed for {email}. They are signed out everywhere.")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    reset_admin_password(sys.argv[1])
