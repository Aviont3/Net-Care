# Access-control tests: parents see only their own children
# ============================================
# A parent login must get 403 on every staff endpoint, and through the
# /parent portal may read only the children linked to their own account.

import uuid
from datetime import date

import pytest
from fastapi.routing import iter_route_contexts

from app.main import app
from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, get_password_hash
from app.models.user import User
from app.models.child import Child, Parent, ChildParent

API = settings.API_V1_PREFIX

# Routes a parent token is allowed to reach (everything else is staff-only).
# /payment-webhooks is public (Stripe calls it) and checks the Stripe signature instead.
# /media/ is public by design: the signed, expiring token is the credential (#28).
# /public/ is the no-login enrollment inquiry form (#43); its route list is pinned in test_enrollment_leads.py.
PARENT_ALLOWED_PREFIXES = (f"{API}/auth", f"{API}/parent/", f"{API}/checkin-codes/me", f"{API}/health", f"{API}/media/", f"{API}/public/", f"{API}/payment-webhooks")


def _token_headers(email: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': email})}"}


def _make_user(db, email: str, role: str) -> User:
    user = User(
        email=email,
        password_hash=get_password_hash("password123"),
        first_name=role.title(),
        last_name="User",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_family(db, surname: str, parent_email: str, user: User | None):
    child = Child(
        first_name="Kid",
        last_name=surname,
        date_of_birth=date(2021, 3, 1),
        gender="female",
        enrollment_date=date(2024, 1, 10),
        is_active=True,
    )
    parent = Parent(
        first_name="Pat",
        last_name=surname,
        email=parent_email,
        phone_primary="555-0100",
        user_id=user.id if user else None,
    )
    db.add_all([child, parent])
    db.flush()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother"))
    db.commit()
    db.refresh(child)
    db.refresh(parent)
    return child, parent


@pytest.fixture
def families(db):
    """Family A has a parent login; family B is another family."""
    parent_user = _make_user(db, "parent.a@example.com", "parent")
    staff_user = _make_user(db, "staff@example.com", "staff")
    child_a, parent_a = _make_family(db, "Alpha", parent_user.email, parent_user)
    child_b, parent_b = _make_family(db, "Bravo", "parent.b@example.com", None)
    return {
        "parent_user": parent_user,
        "staff_user": staff_user,
        "child_a": child_a,
        "child_b": child_b,
        "parent_b": parent_b,
    }


def _staff_routes():
    """Every (method, path) on the API outside /auth and /parent."""
    routes = []
    for route in iter_route_contexts(app.routes):
        if not route.methods or route.path == app.openapi_url or not route.path.startswith(API):
            continue
        if route.path.startswith(PARENT_ALLOWED_PREFIXES):
            continue
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            routes.append((method, route.path))
    return routes


def _fill_path(path: str) -> str:
    """Replace every {param} with a random UUID so the route matches."""
    import re
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


STAFF_ROUTES = _staff_routes()

# Routers that check the role in the handler (not at router level) validate the
# body first, so they need a well-formed body to reach the role check.
VALID_BODIES = {
    f"{API}/checkin-codes/scan": {"code": "NETCARE:abcdefghijkl"},
}


def test_staff_route_inventory_is_not_empty():
    # Guards against the parametrized test below silently checking nothing.
    assert len(STAFF_ROUTES) > 100


@pytest.mark.parametrize("method,path", STAFF_ROUTES, ids=[f"{m} {p}" for m, p in STAFF_ROUTES])
def test_parent_token_gets_403_on_every_staff_endpoint(client, families, method, path):
    headers = _token_headers(families["parent_user"].email)
    body = VALID_BODIES.get(path, {})
    response = client.request(method, _fill_path(path), headers=headers, json=body)
    assert response.status_code == 403, f"{method} {path} returned {response.status_code}"


def test_parent_cannot_read_another_familys_child_record(client, families):
    """The exact leak from the improvement plan: GET /children/{id} as a parent."""
    headers = _token_headers(families["parent_user"].email)
    response = client.get(f"{API}/children/{families['child_b'].id}", headers=headers)
    assert response.status_code == 403


@pytest.mark.parametrize("path", [
    "/children/", "/attendance/", "/activities/", "/incidents/",
    "/parents/", "/medications/authorizations/", "/medications/logs/",
])
def test_parent_cannot_list_staff_collections(client, families, path):
    headers = _token_headers(families["parent_user"].email)
    assert client.get(f"{API}{path}", headers=headers).status_code == 403


def test_staff_can_still_read_child_record(client, families):
    headers = _token_headers(families["staff_user"].email)
    response = client.get(f"{API}/children/{families['child_b'].id}", headers=headers)
    assert response.status_code == 200


def test_unknown_role_is_denied(client, db, families):
    _make_user(db, "odd@example.com", "volunteer")
    headers = _token_headers("odd@example.com")
    assert client.get(f"{API}/children/", headers=headers).status_code == 403


# ---------- Parent portal scoping ----------

def test_parent_portal_lists_only_own_children(client, families):
    headers = _token_headers(families["parent_user"].email)
    response = client.get(f"{API}/parent/children", headers=headers)
    assert response.status_code == 200
    ids = {c["id"] for c in response.json()}
    assert ids == {str(families["child_a"].id)}


@pytest.mark.parametrize("suffix", ["reports", "attendance"])
def test_parent_portal_own_child_allowed(client, families, suffix):
    headers = _token_headers(families["parent_user"].email)
    response = client.get(f"{API}/parent/children/{families['child_a'].id}/{suffix}", headers=headers)
    assert response.status_code == 200


@pytest.mark.parametrize("suffix", ["reports", "attendance"])
def test_parent_portal_other_child_denied(client, families, suffix):
    headers = _token_headers(families["parent_user"].email)
    response = client.get(f"{API}/parent/children/{families['child_b'].id}/{suffix}", headers=headers)
    assert response.status_code == 403


def test_parent_portal_ignores_other_parent_record_with_same_email(client, db, families):
    """
    Parent.email is not unique. A second Parent record that happens to carry this
    parent's email (typo, shared address) must not expose that family's child.
    """
    families["parent_b"].email = families["parent_user"].email
    db.commit()
    headers = _token_headers(families["parent_user"].email)
    ids = {c["id"] for c in client.get(f"{API}/parent/children", headers=headers).json()}
    assert str(families["child_b"].id) not in ids
    response = client.get(f"{API}/parent/children/{families['child_b'].id}/reports", headers=headers)
    assert response.status_code == 403


def test_legacy_parent_without_user_link_matches_by_email(client, db):
    """Accounts made before Parent.user_id existed still see their own child."""
    user = _make_user(db, "legacy@example.com", "parent")
    child, _ = _make_family(db, "Legacy", user.email, None)
    headers = _token_headers(user.email)
    ids = {c["id"] for c in client.get(f"{API}/parent/children", headers=headers).json()}
    assert ids == {str(child.id)}


def test_staff_token_rejected_on_parent_portal(client, families):
    headers = _token_headers(families["staff_user"].email)
    assert client.get(f"{API}/parent/children", headers=headers).status_code == 403


# ---------- Token and role hardening ----------

def test_refresh_token_cannot_be_used_as_access_token(client, families):
    refresh = create_refresh_token({"sub": families["staff_user"].email})
    response = client.get(f"{API}/children/", headers={"Authorization": f"Bearer {refresh}"})
    assert response.status_code == 401


@pytest.mark.parametrize("role", ["parent", "superuser"])
def test_admin_register_rejects_non_staff_roles(client, admin_headers, role):
    response = client.post(
        f"{API}/auth/register",
        headers=admin_headers,
        json={
            "email": f"{role}@example.com",
            "password": "Password123!",
            "first_name": "New",
            "last_name": "User",
            "role": role,
        },
    )
    assert response.status_code == 422


# ---------- QR check-in code (mixed parent/staff router) ----------

def test_parent_gets_own_checkin_code_not_same_email_family(client, db, families):
    families["parent_b"].email = families["parent_user"].email
    db.commit()
    headers = _token_headers(families["parent_user"].email)
    response = client.get(f"{API}/checkin-codes/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["parent_id"] != str(families["parent_b"].id)


def test_staff_cannot_fetch_parent_checkin_code(client, families):
    headers = _token_headers(families["staff_user"].email)
    assert client.get(f"{API}/checkin-codes/me", headers=headers).status_code == 403
