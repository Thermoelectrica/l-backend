"""Tests for the /admin API - user management"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio

from app.config import settings
from app.services.auth import AuthService

PASSWORD = "initial_password_1"
NEW_PASSWORD = "another_password_2"

POST_BODY_TEMPLATE = {
    "full_name": "Созданный Инспектор",
    "username": "",
    "password": PASSWORD,
    "access_level": "INSPECT",
}

ADMIN_ENDPOINTS = [
    ("GET", "/admin/inspector/all", None),
    ("GET", "/admin/inspector/by_id/1", None),
    ("POST", "/admin/inspector", {**POST_BODY_TEMPLATE, "username": "must_not_be_created"}),
    ("PATCH", "/admin/inspector/by_id/1", {"access_level": "VERIFY"}),
    ("POST", "/admin/inspector/by_id/1/reset-password", {"new_password": NEW_PASSWORD}),
    ("GET", "/admin/inspector/by_id/1/plants", None),
    ("PUT", f"/admin/inspector/by_id/1/plants/{uuid4()}", None),
    ("DELETE", f"/admin/inspector/by_id/1/plants/{uuid4()}", None),
    ("GET", "/admin/plant/all", None),
]


def unique_username() -> str:
    return f"admin_test_{uuid4().hex}"


def auth_headers(inspector_id: int, access_level: str = "READ") -> dict[str, str]:
    token = AuthService().create_access_token(inspector_id, uuid4(), access_level)
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def db():
    """Separate connection for seeding and inspecting committed data"""
    conn = await asyncpg.connect(settings.get_database_url())
    yield conn
    await conn.close()


@pytest_asyncio.fixture
async def make_admin(db):
    """
    Factory creating administrators with the lowest access level: is_admin alone must be enough.
    Rows referenced by lesiv.log cannot be deleted, so administrators are demoted afterwards.
    """

    async def _make_admin() -> int:
        return await db.fetchval(
            """
            INSERT INTO lesiv.inspector (full_name, username, password_hash, access_level, is_admin)
            VALUES ('Test Admin', $1, 'not-a-hash', 'READ', TRUE)
            RETURNING id
            """,
            unique_username(),
        )

    yield _make_admin
    await db.execute("UPDATE lesiv.inspector SET is_admin = FALSE WHERE username LIKE 'admin\\_test\\_%'")


@pytest_asyncio.fixture
async def admin_id(make_admin):
    return await make_admin()


@pytest.fixture
def admin_headers(admin_id):
    return auth_headers(admin_id)


@pytest_asyncio.fixture
async def no_other_admins(db):
    """Hide administrators created outside of the test, so that the test controls who is the last one"""
    ids = [r["id"] for r in await db.fetch("SELECT id FROM lesiv.inspector WHERE is_admin AND NOT is_deleted")]
    await db.execute("UPDATE lesiv.inspector SET is_admin = FALSE WHERE id = ANY($1)", ids)
    yield
    await db.execute("UPDATE lesiv.inspector SET is_admin = TRUE WHERE id = ANY($1)", ids)


@pytest.fixture
def created(client, admin_headers):
    """Inspector created through the API"""
    body = {**POST_BODY_TEMPLATE, "username": unique_username()}
    response = client.post("/admin/inspector", json=body, headers=admin_headers)
    assert response.status_code == 201
    return response.json()


@pytest_asyncio.fixture
async def plant_id(db):
    """Plant nobody has access to"""
    plant_id = uuid4()
    await db.execute(
        "INSERT INTO lesiv.plant (id, name, server_modified_at) VALUES ($1, 'Admin Test Plant', CURRENT_TIMESTAMP)",
        plant_id,
    )
    return plant_id


def login(client, username: str, password: str):
    return client.post("/auth/login", json={"username": username, "password": password, "device_id": str(uuid4())})


async def get_log(db, inspector_id: int):
    return await db.fetch(
        "SELECT * FROM lesiv.log WHERE entity_type = 'INSPECTOR' AND entity_id = $1 ORDER BY id", str(inspector_id)
    )


# ============================================================================
# Who may use the API
# ============================================================================


@pytest.mark.parametrize("method,url,body", ADMIN_ENDPOINTS)
def test_admin_api_forbidden_for_non_admin(client, method, url, body):
    """Test that even the highest access level does not give administrator rights"""
    response = client.request(method, url, json=body, headers=auth_headers(5, "VERIFY"))
    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator rights required"


@pytest.mark.parametrize("method,url,body", ADMIN_ENDPOINTS)
def test_admin_api_rejects_anonymous_when_auth_disabled(client, method, url, body):
    """Test that REQUIRE_AUTH=false does not open user management to everyone"""
    assert settings.require_auth is False
    response = client.request(method, url, json=body)
    assert response.status_code == 401


def test_admin_api_rejects_expired_token_even_if_trusted(client, admin_id):
    """Test that TRUST_INVALID_TOKENS=true does not apply to the admin API"""
    with patch("app.services.auth.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime.now(timezone.utc) - timedelta(days=30)
        headers = auth_headers(admin_id)

    original_value = settings.trust_invalid_tokens
    settings.trust_invalid_tokens = True
    try:
        # The same token is accepted by the rest of the API
        assert client.get("/auth/check", headers=headers).status_code == 204
        assert client.get("/admin/inspector/all", headers=headers).status_code == 401
    finally:
        settings.trust_invalid_tokens = original_value


def test_admin_api_rejects_s3_credentials(client, admin_id):
    """Test that S3 callback credentials cannot be used to act as an administrator"""
    import base64

    raw = f"{admin_id}:{settings.s3_access_key_id}:{settings.s3_secret_access_key}"
    headers = {"X-Auth-Token": base64.b64encode(raw.encode()).decode()}
    assert client.get("/auth/check", headers=headers).status_code == 204
    assert client.get("/admin/inspector/all", headers=headers).status_code == 401


def test_admin_api_accepts_x_auth_token(client, admin_headers):
    """Test that the admin API supports the X-Auth-Token header like the rest of the API"""
    headers = {"X-Auth-Token": admin_headers["Authorization"]}
    assert client.get("/admin/inspector/all", headers=headers).status_code == 200


async def test_deleted_admin_is_rejected(client, db, admin_id, admin_headers):
    """Test that a deactivated administrator loses access immediately"""
    await db.execute("UPDATE lesiv.inspector SET is_deleted = TRUE WHERE id = $1", admin_id)
    assert client.get("/admin/inspector/all", headers=admin_headers).status_code == 401


# ============================================================================
# Current user
# ============================================================================


async def test_me_shows_own_rights(client, db, admin_id, admin_headers):
    """Test that users learn their own rights, and that a demotion is visible with the same token"""
    response = client.get("/inspector/me", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["username"].startswith("admin_test_")
    assert data == {
        "id": admin_id,
        "full_name": "Test Admin",
        "username": data["username"],
        "access_level": "READ",
        "is_admin": True,
    }

    await db.execute("UPDATE lesiv.inspector SET is_admin = FALSE WHERE id = $1", admin_id)
    assert client.get("/inspector/me", headers=admin_headers).json()["is_admin"] is False


def test_me_for_non_admin(client):
    """Test that the highest access level is not reported as administrator rights"""
    data = client.get("/inspector/me", headers=auth_headers(5, "VERIFY")).json()
    assert (data["id"], data["access_level"], data["is_admin"]) == (5, "VERIFY", False)


def test_me_requires_authentication(client):
    """Test 401 without a token"""
    settings.require_auth = True
    try:
        assert client.get("/inspector/me").status_code == 401
    finally:
        settings.require_auth = False


def test_admins_are_not_exposed_to_other_users(client, admin_id):
    """Test that the common inspector list does not reveal who the administrators are"""
    items = client.get("/inspector/all").json()["items"]
    inspector = next((x for x in items if x["id"] == admin_id), None)
    assert inspector is not None
    assert "is_admin" not in inspector


# ============================================================================
# Create and read
# ============================================================================


async def test_create_inspector(client, db, admin_id, admin_headers):
    """Test that a created inspector has safe defaults, can log in and is recorded in the log"""
    body = {**POST_BODY_TEMPLATE, "username": unique_username()}
    response = client.post("/admin/inspector", json=body, headers=admin_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["full_name"] == body["full_name"]
    assert data["access_level"] == "INSPECT"
    assert data["is_internal"] is False
    assert data["is_admin"] is False
    assert data["is_deleted"] is False
    assert not any("password" in key for key in data)

    by_id = client.get(f"/admin/inspector/by_id/{data['id']}", headers=admin_headers)
    assert by_id.status_code == 200
    assert by_id.json() == data
    items = client.get("/admin/inspector/all", headers=admin_headers).json()["items"]
    assert next((x for x in items if x["id"] == data["id"]), None) == data

    plants = client.get(f"/admin/inspector/by_id/{data['id']}/plants", headers=admin_headers)
    assert plants.json() == {"items": []}

    assert login(client, body["username"], PASSWORD).status_code == 200

    entries = await get_log(db, data["id"])
    assert [(e["op"], e["inspector_id"]) for e in entries] == [("CREATE", admin_id)]
    assert json.loads(entries[0]["data"])["username"] == body["username"]
    assert PASSWORD not in str(dict(entries[0]))


def test_create_inspector_with_all_plants(client, admin_headers, plant_id):
    """Test that grant_all_plants gives an internal inspector access to existing plants"""
    body = {**POST_BODY_TEMPLATE, "username": unique_username(), "is_internal": True, "grant_all_plants": True}
    response = client.post("/admin/inspector", json=body, headers=admin_headers)
    assert response.status_code == 201

    plants = client.get(f"/admin/inspector/by_id/{response.json()['id']}/plants", headers=admin_headers)
    assert str(plant_id) in [p["id"] for p in plants.json()["items"]]


def test_create_inspector_duplicate_username(client, admin_headers, created):
    """Test that a taken username is rejected"""
    body = {**POST_BODY_TEMPLATE, "username": created["username"]}
    response = client.post("/admin/inspector", json=body, headers=admin_headers)
    assert response.status_code == 400
    assert response.json()["type"] == "unique_violation"


@pytest.mark.parametrize(
    "override",
    [
        {"password": "x" * 5},
        {"password": "я" * 37},  # 37 characters, but 74 bytes
        {"username": "  "},
        {"access_level": "ADMIN"},
        {"access_level": None},
        {"grant_all_plants": True},  # not allowed for external inspectors
        {"is_admim": True},  # misspelled field
    ],
)
def test_create_inspector_invalid_data(client, admin_headers, override):
    """Test that invalid data is rejected"""
    body = {**POST_BODY_TEMPLATE, "username": unique_username(), **override}
    response = client.post("/admin/inspector", json=body, headers=admin_headers)
    assert response.status_code == 422
    assert response.json()["type"] == "request_validation_error"


@pytest.mark.parametrize("method,url,body", [e for e in ADMIN_ENDPOINTS if "/by_id/1" in e[1]])
def test_unknown_inspector(client, admin_headers, method, url, body):
    """Test 404 for a nonexistent inspector"""
    response = client.request(method, url.replace("/by_id/1", "/by_id/2147483647"), json=body, headers=admin_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Inspector not found"


# ============================================================================
# Update
# ============================================================================


async def test_update_inspector(client, db, admin_id, admin_headers, created):
    """Test that only the sent fields change and that the change is recorded in the log"""
    url = f"/admin/inspector/by_id/{created['id']}"
    response = client.patch(url, json={"access_level": "MODIFY", "is_internal": True}, headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["server_modified_at"] > created["server_modified_at"]
    assert data == {
        **created,
        "access_level": "MODIFY",
        "is_internal": True,
        "server_modified_at": data["server_modified_at"],
    }

    entry = (await get_log(db, created["id"]))[-1]
    assert (entry["op"], entry["inspector_id"]) == ("UPDATE", admin_id)
    assert json.loads(entry["data"]) == {
        "access_level": {"old": "INSPECT", "new": "MODIFY"},
        "is_internal": {"old": False, "new": True},
    }


async def test_update_inspector_without_changes(client, db, admin_headers, created):
    """Test that an update that changes nothing leaves the timestamp and the log alone"""
    url = f"/admin/inspector/by_id/{created['id']}"
    for body in ({}, {"access_level": created["access_level"]}):
        response = client.patch(url, json=body, headers=admin_headers)
        assert response.status_code == 200
        assert response.json() == created
    assert len(await get_log(db, created["id"])) == 1


@pytest.mark.parametrize("body", [{"full_name": None}, {"full_name": ""}, {"username": "x"}, {"password": "x" * 10}])
def test_update_inspector_invalid_data(client, admin_headers, created, body):
    """Test that nulls and fields that cannot be changed here are rejected"""
    response = client.patch(f"/admin/inspector/by_id/{created['id']}", json=body, headers=admin_headers)
    assert response.status_code == 422


def test_deactivate_and_restore_inspector(client, admin_headers, created):
    """Test that a deactivated inspector is cut off at once and old sessions stay dead after restoring"""
    tokens = login(client, created["username"], PASSWORD).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get("/auth/check", headers=headers).status_code == 204
    url = f"/admin/inspector/by_id/{created['id']}"

    response = client.patch(url, json={"is_deleted": True}, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["is_deleted"] is True

    settings.require_auth = True
    try:
        assert client.get("/plant/all", headers=headers).status_code == 401
        assert client.get("/auth/check", headers=headers).status_code == 401
    finally:
        settings.require_auth = False
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert login(client, created["username"], PASSWORD).status_code == 401

    # Mobile clients must learn about the deletion too
    items = client.get("/inspector/all").json()["items"]
    assert next(x for x in items if x["id"] == created["id"])["is_deleted"] is True

    assert client.patch(url, json={"is_deleted": False}, headers=admin_headers).status_code == 200
    assert login(client, created["username"], PASSWORD).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


# ============================================================================
# Last administrator
# ============================================================================


@pytest.mark.parametrize("body", [{"is_admin": False}, {"is_deleted": True}])
async def test_last_admin_is_protected(client, no_other_admins, make_admin, body):
    """Test that the last administrator cannot be removed, but any other one can"""
    first, second = await make_admin(), await make_admin()
    headers = auth_headers(first)

    assert client.patch(f"/admin/inspector/by_id/{second}", json=body, headers=headers).status_code == 200

    response = client.patch(f"/admin/inspector/by_id/{first}", json=body, headers=headers)
    assert response.status_code == 409
    assert "last active administrator" in response.json()["detail"]

    # Other changes are still possible
    response = client.patch(f"/admin/inspector/by_id/{first}", json={"full_name": "Renamed"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["is_admin"] is True


async def test_admins_cannot_remove_each_other_concurrently(client, db, no_other_admins, make_admin):
    """Test that two administrators demoting each other at the same time leave one of them in place"""
    for _ in range(5):
        first, second = await make_admin(), await make_admin()

        def demote(by: int, whom: int) -> int:
            url = f"/admin/inspector/by_id/{whom}"
            return client.patch(url, json={"is_admin": False}, headers=auth_headers(by)).status_code

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(demote, (first, second), (second, first)))

        # The loser is refused either as the last administrator or as no longer an administrator
        assert results.count(200) == 1
        assert {409, 403} & set(results)
        ids = [r["id"] for r in await db.fetch("SELECT id FROM lesiv.inspector WHERE is_admin AND NOT is_deleted")]
        assert len(ids) == 1
        await db.execute("UPDATE lesiv.inspector SET is_admin = FALSE WHERE id = ANY($1)", ids)


# ============================================================================
# Password reset
# ============================================================================


async def test_reset_password(client, db, admin_id, admin_headers, created):
    """Test that a reset replaces the password and revokes refresh tokens"""
    tokens = login(client, created["username"], PASSWORD).json()

    url = f"/admin/inspector/by_id/{created['id']}/reset-password"
    response = client.post(url, json={"new_password": NEW_PASSWORD}, headers=admin_headers)
    assert response.status_code == 204

    assert login(client, created["username"], PASSWORD).status_code == 401
    assert login(client, created["username"], NEW_PASSWORD).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401

    entry = (await get_log(db, created["id"]))[-1]
    assert (entry["inspector_id"], entry["message"]) == (admin_id, "Inspector password reset")
    assert NEW_PASSWORD not in str(dict(entry))


def test_shortest_allowed_password(client, admin_headers, created):
    """Test that a password of 6 characters is accepted and can be used to log in"""
    url = f"/admin/inspector/by_id/{created['id']}/reset-password"
    response = client.post(url, json={"new_password": "abc123"}, headers=admin_headers)
    assert response.is_success
    assert login(client, created["username"], "abc123").status_code == 200


def test_password_rules_apply_to_own_password_change(client, created):
    """Test that /auth/change-password follows the same rules for new passwords"""
    token = login(client, created["username"], PASSWORD).json()["access_token"]
    response = client.post(
        "/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "x" * 5, "device_id": str(uuid4())},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
    assert "new_password" in response.json()["message"]


# ============================================================================
# Plant access
# ============================================================================


async def test_grant_and_revoke_plant_access(client, db, admin_id, admin_headers, created, plant_id):
    """Test that access appears and disappears, and that repeated requests change nothing"""
    url = f"/admin/inspector/by_id/{created['id']}/plants"
    headers = auth_headers(created["id"])
    assert client.get(f"/plant/by_id/{plant_id}", headers=headers).status_code == 403

    for _ in range(2):
        assert client.put(f"{url}/{plant_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/plant/by_id/{plant_id}", headers=headers).status_code == 200
    assert [p["id"] for p in client.get("/plant/all", headers=headers).json()["items"]] == [str(plant_id)]
    assert client.get(url, headers=admin_headers).json() == {
        "items": [{"id": str(plant_id), "name": "Admin Test Plant", "is_deleted": False}]
    }

    for _ in range(2):
        assert client.delete(f"{url}/{plant_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/plant/by_id/{plant_id}", headers=headers).status_code == 403
    assert client.get(url, headers=admin_headers).json() == {"items": []}

    entries = [(e["message"], e["plant_id"], e["inspector_id"]) for e in (await get_log(db, created["id"]))[1:]]
    assert entries == [("Plant access granted", plant_id, admin_id), ("Plant access revoked", plant_id, admin_id)]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_plant_access_unknown_plant(client, admin_headers, created, method):
    """Test 404 for a nonexistent plant"""
    url = f"/admin/inspector/by_id/{created['id']}/plants/{uuid4()}"
    response = client.request(method, url, headers=admin_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Plant not found"


def test_admin_sees_all_plants(client, admin_headers, plant_id):
    """Test that an administrator can choose from plants they have no access to, but cannot open them"""
    items = client.get("/admin/plant/all", headers=admin_headers).json()["items"]
    plant = next((x for x in items if x["id"] == str(plant_id)), None)
    assert plant == {"id": str(plant_id), "name": "Admin Test Plant", "is_deleted": False}

    assert client.get(f"/plant/by_id/{plant_id}", headers=admin_headers).status_code == 403


# ============================================================================
# Secrets in logs
# ============================================================================


@pytest.mark.parametrize(
    "url,body",
    [
        ("/auth/login", {"username": "x", "password": "SECRET-VALUE"}),
        ("/auth/change-password", {"old_password": "SECRET-VALUE", "new_password": "SECRET" * 13}),
        ("/admin/inspector", {**POST_BODY_TEMPLATE, "password": "SECRET" * 13}),
        ("/admin/inspector/by_id/1/reset-password", {"new_password": "SECRET" * 13}),
    ],
)
def test_validation_errors_do_not_log_secrets(client, admin_headers, caplog, url, body):
    """Test that a rejected request does not write its passwords to the log"""
    assert client.post(url, json=body, headers=admin_headers).status_code == 422
    record = next(r for r in caplog.records if r.getMessage() == "Request Validation Error")
    assert "SECRET" not in caplog.text
    assert "SECRET" not in str(record.__dict__)
    assert "Field:" in record.__dict__["validation_errors"]


def test_validation_errors_of_other_endpoints_keep_input(client, caplog):
    """Test that rejected input is still logged where it cannot contain secrets"""
    assert client.put("/plant", json={"id": "BAD-VALUE"}).status_code == 422
    assert "BAD-VALUE" in caplog.text
