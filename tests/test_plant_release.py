"""Tests for releasing a plant claim: only the claiming device or an administrator may do it"""

import json
from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio

from app.config import settings
from app.services.auth import AuthService

PUT_BODY_TEMPLATE = {
    "name": "Release Test Plant",
    "server_modified_at": "2024-01-01T00:00:00Z",
    "is_deleted": False,
    "facilities": [],
}

OWNER_ID = 1
OTHER_USER_ID = 3
READER_ID = 4


def device_headers(inspector_id: int, access_level: str = "MODIFY") -> dict[str, str]:
    """Headers of the inspector on a new device"""
    token = AuthService().create_access_token(inspector_id, uuid4(), access_level)
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def db():
    """Separate connection for seeding and inspecting committed data"""
    conn = await asyncpg.connect(settings.get_database_url())
    yield conn
    await conn.close()


@pytest.fixture
def plant_id():
    return uuid4()


@pytest.fixture
def plant_data(plant_id):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(plant_id)
    return data


@pytest.fixture
def owner_headers():
    return device_headers(OWNER_ID)


@pytest.fixture
def plant(client, plant_data, owner_headers):
    """Plant that is not claimed. Inspectors 1 and 3 get access to it automatically"""
    response = client.put("/plant", json=plant_data, headers=owner_headers)
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def claimed_plant(client, plant, plant_id, owner_headers):
    """Plant claimed by the owner's device"""
    response = client.post(f"/plant/by_id/{plant_id}/claim", headers=owner_headers)
    assert response.status_code == 200
    return response.json()


@pytest_asyncio.fixture
async def admin_id(db):
    """
    Administrator with the lowest access level: is_admin alone must be enough.
    Rows referenced by lesiv.log cannot be deleted, so the administrator is demoted afterwards.
    """
    inspector_id = await db.fetchval(
        """
        INSERT INTO lesiv.inspector (full_name, username, password_hash, access_level, is_admin)
        VALUES ('Release Test Admin', $1, 'not-a-hash', 'READ', TRUE)
        RETURNING id
        """,
        f"release_test_{uuid4().hex}",
    )
    yield inspector_id
    await db.execute("UPDATE lesiv.inspector SET is_admin = FALSE WHERE id = $1", inspector_id)


@pytest.fixture
def admin_headers(admin_id):
    return device_headers(admin_id, "READ")


async def grant_access(db, inspector_id: int, plant_id) -> None:
    await db.execute(
        "INSERT INTO lesiv.inspector_plant_access (inspector_id, plant_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
        inspector_id,
        plant_id,
    )


async def make_claim_stale(db, plant_id) -> None:
    await db.execute(
        "UPDATE lesiv.plant SET claimed_at = claimed_at - $2::interval WHERE id = $1", plant_id, timedelta(days=2)
    )


async def get_log(db, plant_id):
    return await db.fetch(
        "SELECT * FROM lesiv.log WHERE entity_type = 'PLANT' AND entity_id = $1 ORDER BY id", str(plant_id)
    )


def assert_released(response) -> None:
    assert response.status_code == 200
    data = response.json()
    assert data["claimed_by_device_id"] is None
    assert data["claimed_by_user_id"] is None
    assert data["claimed_at"] is None


def assert_claimed_by_another_device(response) -> None:
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["message"] == "Plant is claimed by another device"
    assert [c["field"] for c in detail["conflicts"]] == ["claimed_by_device_id"]


# ============================================================================
# Ordinary users
# ============================================================================


async def test_claiming_device_can_release(client, db, claimed_plant, plant_id, owner_headers):
    """Test that the claiming device releases its own claim, and that repeating the request is safe"""
    for _ in range(2):
        assert_released(client.post(f"/plant/by_id/{plant_id}/release", headers=owner_headers))
    assert await get_log(db, plant_id) == []


@pytest.mark.parametrize("inspector_id", [OTHER_USER_ID, OWNER_ID])
def test_another_device_cannot_release(client, claimed_plant, plant_id, owner_headers, inspector_id):
    """Test that neither another user nor the same user on another device can release the claim"""
    response = client.post(f"/plant/by_id/{plant_id}/release", headers=device_headers(inspector_id))
    assert_claimed_by_another_device(response)

    # The claim and server_modified_at are untouched
    assert client.get(f"/plant/by_id/{plant_id}", headers=owner_headers).json() == claimed_plant


def test_same_user_can_claim_and_release_from_new_device(client, claimed_plant, plant_id):
    """Test that a user who lost the device can recover without an administrator"""
    headers = device_headers(OWNER_ID)
    assert client.post(f"/plant/by_id/{plant_id}/claim", headers=headers).status_code == 200
    assert_released(client.post(f"/plant/by_id/{plant_id}/release", headers=headers))


async def test_stale_claim_must_be_taken_over_before_release(client, db, claimed_plant, plant_id):
    """Test that a stale claim is not an exception: another user has to claim the plant first"""
    await make_claim_stale(db, plant_id)
    headers = device_headers(OTHER_USER_ID)

    assert_claimed_by_another_device(client.post(f"/plant/by_id/{plant_id}/release", headers=headers))

    assert client.post(f"/plant/by_id/{plant_id}/claim", headers=headers).status_code == 200
    assert_released(client.post(f"/plant/by_id/{plant_id}/release", headers=headers))


async def test_reader_cannot_release(client, db, claimed_plant, plant_id):
    """Test that a user without administrator rights still needs MODIFY level"""
    await grant_access(db, READER_ID, plant_id)
    response = client.post(f"/plant/by_id/{plant_id}/release", headers=device_headers(READER_ID, "READ"))
    assert response.status_code == 403


def test_release_unknown_plant(client):
    """Test 404 for a nonexistent plant"""
    response = client.post(f"/plant/by_id/{uuid4()}/release")
    assert response.status_code == 404
    assert response.json()["detail"] == "Plant not found"


# ============================================================================
# Administrators
# ============================================================================


@pytest.mark.parametrize("stale", [False, True])
async def test_admin_can_release_any_claim(client, db, claimed_plant, plant_id, admin_id, admin_headers, stale):
    """Test that an administrator removes a claim of another device, and that it is logged"""
    await grant_access(db, admin_id, plant_id)
    if stale:
        await make_claim_stale(db, plant_id)

    response = client.post(f"/plant/by_id/{plant_id}/release", headers=admin_headers)
    assert_released(response)
    assert response.json()["server_modified_at"] > claimed_plant["server_modified_at"]

    entries = await get_log(db, plant_id)
    assert len(entries) == 1
    assert entries[0]["inspector_id"] == admin_id
    assert entries[0]["plant_id"] == plant_id
    assert entries[0]["op"] == "UPDATE"
    data = json.loads(entries[0]["data"])
    assert data["claimed_by_user_id"] == OWNER_ID
    assert data["claimed_by_device_id"] == claimed_plant["claimed_by_device_id"]
    assert data["claimed_at"] is not None


async def test_old_device_loses_the_claim_after_admin_release(
    client, db, claimed_plant, plant_id, admin_id, admin_headers, owner_headers
):
    """Test that the old device can no longer edit the plant, and that another user can claim it"""
    await grant_access(db, admin_id, plant_id)
    released = client.post(f"/plant/by_id/{plant_id}/release", headers=admin_headers)
    assert_released(released)

    response = client.put("/plant", json=released.json(), headers=owner_headers)
    assert response.status_code == 409
    assert response.json()["detail"]["message"] == "Plant must be claimed before modification"

    response = client.post(f"/plant/by_id/{plant_id}/claim", headers=device_headers(OTHER_USER_ID))
    assert response.status_code == 200
    assert response.json()["claimed_by_user_id"] == OTHER_USER_ID


def test_admin_without_plant_access_cannot_release(client, claimed_plant, plant_id, admin_headers, owner_headers):
    """Test that administrator rights do not open a plant the administrator has no access to"""
    response = client.post(f"/plant/by_id/{plant_id}/release", headers=admin_headers)
    assert response.status_code == 403
    assert client.get(f"/plant/by_id/{plant_id}", headers=owner_headers).json() == claimed_plant


async def test_admin_release_of_unclaimed_plant_is_not_logged(client, db, plant, plant_id, admin_id, admin_headers):
    """Test that releasing a plant nobody claimed succeeds without a log entry"""
    await grant_access(db, admin_id, plant_id)
    assert_released(client.post(f"/plant/by_id/{plant_id}/release", headers=admin_headers))
    assert await get_log(db, plant_id) == []
