"""
Reset a throwaway database and load the fixed data the Playwright E2E tests use.

    DATABASE_URL=postgresql://.../netcare_e2e python scripts/seed_e2e.py

This DROPS EVERY TABLE before seeding, so it refuses to run unless the database
name contains "e2e" or "test", or E2E_ALLOW_RESET=1 is set.

Accounts (also in frontend/e2e/accounts.ts):
  admin@e2e.example.com  / E2eAdmin!234   (admin)
  staff@e2e.example.com  / E2eStaff!234   (staff)
  parent.a@e2e.example.com / E2eParent!234 (parent of Ava Anderson)
  parent.b@e2e.example.com / E2eParent!234 (parent of Ben Brooks)
  parent.c@e2e.example.com / E2eParent!234 (parent of Cody and Cleo Cruz)
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.engine import make_url  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import get_password_hash  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
import importlib  # noqa: E402
import pkgutil  # noqa: E402

import app.models  # noqa: E402

# Import every model module so create_all builds every table (app/models/__init__
# does not import them all, e.g. cacfp).
for _mod in pkgutil.iter_modules(app.models.__path__):
    importlib.import_module(f"app.models.{_mod.name}")
from app.models.child import Child, ChildParent, Parent  # noqa: E402
from app.models.user import User  # noqa: E402

# Fixed QR check-in code for family B, so the kiosk test can "scan" it.
FAMILY_B_CHECKIN_CODE = "e2e-family-b-checkin-code"


def _guard() -> None:
    db_name = (make_url(settings.DATABASE_URL).database or "").lower()
    if os.environ.get("E2E_ALLOW_RESET") == "1":
        return
    if "e2e" in db_name or "test" in db_name:
        return
    sys.exit(
        f"Refusing to reset database '{db_name}'. Use a database whose name "
        "contains 'e2e' or 'test', or set E2E_ALLOW_RESET=1."
    )


def _user(db, email, password, first, last, role) -> User:
    user = User(
        email=email,
        password_hash=get_password_hash(password),
        first_name=first,
        last_name=last,
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _family(db, user: User, phone: str, child_first: str, child_last: str, checkin_code=None):
    parent = Parent(
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        user_id=user.id,
        phone_primary=phone,
        is_primary_contact=True,
        checkin_code=checkin_code,
    )
    child = Child(
        first_name=child_first,
        last_name=child_last,
        date_of_birth=date.today() - timedelta(days=365 * 3),
        enrollment_date=date.today() - timedelta(days=90),
        is_active=True,
    )
    db.add_all([parent, child])
    db.flush()
    db.add(
        ChildParent(
            child_id=child.id,
            parent_id=parent.id,
            relationship_type="mother",
            is_primary=True,
            has_custody=True,
            can_pickup=True,
        )
    )
    return parent, child


def main() -> None:
    _guard()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        _user(db, "admin@e2e.example.com", "E2eAdmin!234", "Ada", "Admin", "admin")
        _user(db, "staff@e2e.example.com", "E2eStaff!234", "Sam", "Staff", "staff")
        pa = _user(db, "parent.a@e2e.example.com", "E2eParent!234", "Alice", "Anderson", "parent")
        pb = _user(db, "parent.b@e2e.example.com", "E2eParent!234", "Brenda", "Brooks", "parent")
        pc = _user(db, "parent.c@e2e.example.com", "E2eParent!234", "Carmen", "Cruz", "parent")
        _family(db, pa, "312-555-0101", "Ava", "Anderson")
        _family(db, pb, "312-555-0102", "Ben", "Brooks", FAMILY_B_CHECKIN_CODE)
        carmen, _ = _family(db, pc, "312-555-0103", "Cody", "Cruz")
        cleo = Child(first_name="Cleo", last_name="Cruz", date_of_birth=date.today() - timedelta(days=365 * 4),
                     enrollment_date=date.today() - timedelta(days=90), is_active=True)
        db.add(cleo)
        db.flush()
        db.add(ChildParent(child_id=cleo.id, parent_id=carmen.id, relationship_type="mother", is_primary=True))
        db.commit()
    finally:
        db.close()
    print("E2E database seeded.")


if __name__ == "__main__":
    main()
