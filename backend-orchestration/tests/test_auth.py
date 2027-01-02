from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.user import User
from src.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    authenticate_user,
    register_user,
)
from tests.conftest import bearer


def test_register_and_authenticate_user(db_session: Session) -> None:
    user = register_user(db_session, "Alice", "alice@example.com", "correct-horse-123")

    assert user.user_id is not None
    assert user.password_hash != "correct-horse-123"
    assert authenticate_user(db_session, "alice@example.com", "correct-horse-123").user_id == user.user_id


def test_auth_service_rejects_duplicate_email_and_bad_password(db_session: Session) -> None:
    register_user(db_session, "Alice", "alice@example.com", "correct-horse-123")

    try:
        register_user(db_session, "Other", "alice@example.com", "correct-horse-123")
    except EmailAlreadyRegisteredError:
        pass
    else:
        raise AssertionError("duplicate email was accepted")

    try:
        authenticate_user(db_session, "alice@example.com", "wrong-password")
    except InvalidCredentialsError:
        pass
    else:
        raise AssertionError("invalid password was accepted")


def test_register_login_me_and_logout_revoke_token(client: TestClient) -> None:
    registered = client.post(
        "/api/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "correct-horse-123"},
    )
    assert registered.status_code == 201
    assert registered.json()["role"] == "USER"

    duplicate = client.post(
        "/api/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "correct-horse-123"},
    )
    assert duplicate.status_code == 409

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "incorrect-password"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "correct-horse-123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    logout = client.post("/api/auth/logout", headers=bearer(token))
    assert logout.status_code == 204
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_protected_route_rejects_missing_or_invalid_token(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 403
    assert client.get("/api/auth/me", headers=bearer("not-a-jwt")).status_code == 401


def test_admin_role_is_required_for_user_list(
    client: TestClient, registered_user: tuple[dict, str], registered_admin: tuple[dict, str]
) -> None:
    assert client.get("/api/users", headers=bearer(registered_user[1])).status_code == 403
    response = client.get("/api/users", headers=bearer(registered_admin[1]))
    assert response.status_code == 200
    assert {user["email"] for user in response.json()} == {"user@example.com", "admin@example.com"}


def test_role_change_revokes_the_target_users_token(
    client: TestClient, registered_user: tuple[dict, str], registered_admin: tuple[dict, str]
) -> None:
    user, user_token = registered_user
    admin_token = registered_admin[1]

    changed = client.patch(
        f"/api/users/{user['user_id']}/role",
        headers=bearer(admin_token),
        json={"role": "ADMIN"},
    )
    assert changed.status_code == 200
    assert changed.json()["role"] == "ADMIN"
    assert client.get("/api/auth/me", headers=bearer(user_token)).status_code == 401

    self_change = client.patch(
        f"/api/users/{registered_admin[0]['user_id']}/role",
        headers=bearer(admin_token),
        json={"role": "USER"},
    )
    assert self_change.status_code == 403


def test_profile_update_rejects_duplicate_email_and_revokes_token(
    client: TestClient, registered_user: tuple[dict, str], registered_admin: tuple[dict, str]
) -> None:
    user, token = registered_user
    duplicate_email = client.patch(
        "/api/users/me",
        headers=bearer(token),
        json={"name": "Changed", "email": "admin@example.com"},
    )
    assert duplicate_email.status_code == 409

    updated = client.patch(
        "/api/users/me",
        headers=bearer(token),
        json={"name": "Alice Updated", "email": user["email"]},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Alice Updated"
    # Name-only updates preserve the current session.
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 200

    changed_email = client.patch(
        "/api/users/me",
        headers=bearer(token),
        json={"name": "Alice Updated", "email": "alice-new@example.com"},
    )
    assert changed_email.status_code == 200
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401

