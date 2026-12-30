"""Integration tests for the aqua, dust and oil indicator API"""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.services.auth import AuthService

PUT_BODY_TEMPLATE = {
    "indicator_type": "AQUA",
    "qr_code": "AQ-000123",
    "installed_at": "2024-01-01T10:00:00Z",
    "installed_by_inspector_id": 1,
    "removed_at": None,
    "removed_by_inspector_id": None,
    "is_deleted": False,
    "server_modified_at": "2024-01-01T10:00:00Z",
}


@pytest.fixture
def plant_id():
    return uuid4()


@pytest.fixture
def facility_id():
    return uuid4()


@pytest.fixture
def equipment_id():
    return uuid4()


@pytest.fixture
def indicator_id():
    return uuid4()


@pytest.fixture
def indicator_data(indicator_id, plant_id, facility_id, equipment_id, seed_test_equipment):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(indicator_id)
    data["equipment_id"] = str(equipment_id)
    return data


def _auth_headers(inspector_id: int, access_level: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {AuthService().create_access_token(inspector_id, uuid4(), access_level)}"}


# ============================================================================
# CRUD
# ============================================================================


@pytest.mark.parametrize("indicator_type", ["AQUA", "DUST", "OIL"])
def test_create_indicator(client: TestClient, indicator_data, indicator_id, equipment_id, indicator_type):
    """A new indicator is stored and returned by GET /by_id. The seeded plant is not claimed: no claim is needed"""
    indicator_data["indicator_type"] = indicator_type
    response = client.put("/indicator", json=indicator_data)
    assert response.status_code == 200

    data = response.json()
    assert data["id"] == str(indicator_id)
    assert data["equipment_id"] == str(equipment_id)
    assert data["indicator_type"] == indicator_type
    assert data["qr_code"] == "AQ-000123"
    assert datetime.fromisoformat(data["installed_at"]) == datetime(2024, 1, 1, 10, 0, tzinfo=timezone.utc)
    assert data["installed_by_inspector_id"] == 1
    assert data["removed_at"] is None
    assert data["removed_by_inspector_id"] is None
    assert data["is_deleted"] is False
    assert data["server_modified_at"] != indicator_data["server_modified_at"]

    stored = client.get(f"/indicator/by_id/{indicator_id}")
    assert stored.status_code == 200
    assert stored.json() == data


def test_get_nonexistent_indicator(client: TestClient):
    """GET /by_id for an unknown ID returns 404"""
    response = client.get(f"/indicator/by_id/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Indicator not found"


def test_update_indicator(client: TestClient, indicator_data):
    """A wrongly scanned code can be corrected with the current server_modified_at"""
    created = client.put("/indicator", json=indicator_data).json()

    created["qr_code"] = "AQ-000124"
    response = client.put("/indicator", json=created)
    assert response.status_code == 200
    assert response.json()["qr_code"] == "AQ-000124"
    assert response.json()["server_modified_at"] != created["server_modified_at"]


def test_logical_delete_indicator(client: TestClient, indicator_data, indicator_id, plant_id):
    """is_deleted=true is stored, and the indicator is still returned to clients"""
    created = client.put("/indicator", json=indicator_data).json()

    created["is_deleted"] = True
    assert client.put("/indicator", json=created).status_code == 200

    assert client.get(f"/indicator/by_id/{indicator_id}").json()["is_deleted"] is True
    items = client.get(f"/indicator/by_plant_id/{plant_id}").json()
    assert [(x["id"], x["is_deleted"]) for x in items] == [(str(indicator_id), True)]


# ============================================================================
# Replacement and removal
# ============================================================================


def test_replace_indicator(client: TestClient, indicator_data, equipment_id):
    """Replacing is one PUT of the new indicator: the old one is not changed, both are in the history"""
    old = client.put("/indicator", json=indicator_data).json()

    new = {**indicator_data, "id": str(uuid4()), "qr_code": "AQ-000200", "installed_at": "2024-02-01T10:00:00Z"}
    response = client.put("/indicator", json=new)
    assert response.status_code == 200

    history = client.get(f"/indicator/by_equipment_id/{equipment_id}").json()
    assert history == [response.json(), old]


def test_late_installation_is_ordered_by_device_time(client: TestClient, indicator_data, equipment_id):
    """An earlier installation that is synchronized later takes its place in the history by installed_at"""
    newer = {**indicator_data, "id": str(uuid4()), "installed_at": "2024-02-01T10:00:00Z"}
    client.put("/indicator", json=newer)
    client.put("/indicator", json=indicator_data)

    history = client.get(f"/indicator/by_equipment_id/{equipment_id}").json()
    assert [x["id"] for x in history] == [newer["id"], indicator_data["id"]]


def test_remove_indicator(client: TestClient, indicator_data, indicator_id):
    """An indicator can be removed without a replacement, by another inspector"""
    created = client.put("/indicator", json=indicator_data).json()

    created["removed_at"] = "2024-03-01T10:00:00Z"
    created["removed_by_inspector_id"] = 2
    response = client.put("/indicator", json=created)
    assert response.status_code == 200

    stored = client.get(f"/indicator/by_id/{indicator_id}").json()
    assert datetime.fromisoformat(stored["removed_at"]) == datetime(2024, 3, 1, 10, 0, tzinfo=timezone.utc)
    assert stored["removed_by_inspector_id"] == 2
    assert stored["installed_by_inspector_id"] == 1
    assert stored["is_deleted"] is False


def test_same_qr_code_can_be_installed_again(client: TestClient, indicator_data):
    """qr_code is not unique: an indicator can be moved, and offline devices can install it twice"""
    assert client.put("/indicator", json=indicator_data).status_code == 200

    indicator_data["id"] = str(uuid4())
    assert client.put("/indicator", json=indicator_data).status_code == 200


# ============================================================================
# Optimistic locking
# ============================================================================


def test_concurrent_modification_detected(client: TestClient, indicator_data):
    """A stale server_modified_at is rejected with 409, force=true overwrites"""
    client.put("/indicator", json=indicator_data)

    indicator_data["qr_code"] = "AQ-STALE"
    response = client.put("/indicator?force=false", json=indicator_data)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["type"] == "conflict"
    assert detail["message"] == "Indicator was modified by another client"
    assert detail["conflicts"][0]["field"] == "server_modified_at"

    response = client.put("/indicator?force=true", json=indicator_data)
    assert response.status_code == 200
    assert response.json()["qr_code"] == "AQ-STALE"


# ============================================================================
# Lists
# ============================================================================


def test_get_by_plant_id(client: TestClient, indicator_data, plant_id):
    """GET /by_plant_id returns a bare list and honours modified_since (strictly greater)"""
    created = client.put("/indicator", json=indicator_data).json()

    response = client.get(f"/indicator/by_plant_id/{plant_id}")
    assert response.status_code == 200
    assert response.json() == [created]

    params = {"modified_since": created["server_modified_at"]}
    assert client.get(f"/indicator/by_plant_id/{plant_id}", params=params).json() == []

    updated = client.put("/indicator", json=created).json()
    assert client.get(f"/indicator/by_plant_id/{plant_id}", params=params).json() == [updated]


def test_get_by_plant_id_other_plant(client: TestClient, indicator_data):
    """Indicators of one plant are not returned for another plant"""
    client.put("/indicator", json=indicator_data)

    response = client.get(f"/indicator/by_plant_id/{uuid4()}")
    assert response.status_code == 200
    assert response.json() == []


def test_get_by_equipment_id(client: TestClient, indicator_data, equipment_id):
    """GET /by_equipment_id returns an empty list without indicators and 404 for unknown equipment"""
    response = client.get(f"/indicator/by_equipment_id/{equipment_id}")
    assert response.status_code == 200
    assert response.json() == []

    response = client.get(f"/indicator/by_equipment_id/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Equipment not found"


def test_get_all(client: TestClient, indicator_data, indicator_id):
    """GET /all returns {'items': [...]} and honours modified_since"""
    created = client.put("/indicator", json=indicator_data).json()

    response = client.get("/indicator/all")
    assert response.status_code == 200
    item = next((x for x in response.json()["items"] if x["id"] == str(indicator_id)), None)
    assert item == created

    response = client.get("/indicator/all", params={"modified_since": created["server_modified_at"]})
    assert all(x["id"] != str(indicator_id) for x in response.json()["items"])


# ============================================================================
# Validation
# ============================================================================


def test_unknown_equipment_rejected(client: TestClient, indicator_data):
    """PUT with an unknown equipment_id returns 400"""
    indicator_data["equipment_id"] = str(uuid4())
    response = client.put("/indicator", json=indicator_data)
    assert response.status_code == 400
    assert "not found" in response.json()["detail"]


def test_unknown_inspector_rejected(client: TestClient, indicator_data):
    """PUT with an unknown installed_by_inspector_id is rejected by the FK"""
    indicator_data["installed_by_inspector_id"] = 999999
    response = client.put("/indicator", json=indicator_data)
    assert response.status_code == 400
    assert response.json()["type"] == "foreign_key_violation"


@pytest.mark.parametrize("force", ["false", "true"])
def test_indicator_type_cannot_be_changed(client: TestClient, indicator_data, force):
    """indicator_type of an existing indicator is immutable, regardless of force"""
    created = client.put("/indicator", json=indicator_data).json()

    created["indicator_type"] = "DUST"
    response = client.put(f"/indicator?force={force}", json=created)
    assert response.status_code == 400
    assert "Cannot change indicator_type" in response.json()["detail"]


async def test_equipment_cannot_be_changed(client: TestClient, indicator_data, facility_id, indicator_id, equipment_id):
    """equipment_id of an existing indicator is immutable: moving it creates a new record"""
    created = client.put("/indicator", json=indicator_data).json()

    other_equipment_id = uuid4()
    conn = await asyncpg.connect(settings.get_database_url())
    try:
        await conn.execute(
            "INSERT INTO lesiv.equipment (id, facility_id, name) VALUES ($1, $2, 'Other Equipment')",
            other_equipment_id,
            facility_id,
        )
    finally:
        await conn.close()

    created["equipment_id"] = str(other_equipment_id)
    response = client.put("/indicator", json=created)
    assert response.status_code == 400
    assert "Cannot change equipment_id" in response.json()["detail"]
    assert client.get(f"/indicator/by_id/{indicator_id}").json()["equipment_id"] == str(equipment_id)


@pytest.mark.parametrize(
    "fields",
    [
        {"qr_code": ""},
        {"qr_code": None},
        {"indicator_type": "SMOKE"},
        {"removed_at": "2024-03-01T10:00:00Z"},
        {"removed_by_inspector_id": 1},
    ],
)
def test_invalid_body_rejected(client: TestClient, indicator_data, fields):
    """An empty code, an unknown type and an incomplete removal are rejected with 422"""
    indicator_data.update(fields)
    response = client.put("/indicator", json=indicator_data)
    assert response.status_code == 422
    assert response.json()["type"] == "request_validation_error"


# ============================================================================
# Permissions
# ============================================================================


async def test_read_level_cannot_put(client: TestClient, indicator_data, plant_id, grant_plant_access):
    """READ level can read indicators of an accessible plant but cannot change them"""
    client.put("/indicator", json=indicator_data)
    await grant_plant_access(plant_id, 4)
    headers = _auth_headers(4, "READ")

    assert client.get(f"/indicator/by_plant_id/{plant_id}", headers=headers).status_code == 200
    response = client.put("/indicator", json=indicator_data, headers=headers)
    assert response.status_code == 403
    assert "Access level INSPECT required" in response.json()["detail"]


def test_inspect_level_can_put(client: TestClient, indicator_data, inspect_level_inspector_id):
    """INSPECT level is enough to install and remove an indicator, without a claim"""
    headers = _auth_headers(inspect_level_inspector_id, "INSPECT")
    indicator_data["installed_by_inspector_id"] = inspect_level_inspector_id

    response = client.put("/indicator", json=indicator_data, headers=headers)
    assert response.status_code == 200

    created = response.json()
    created["removed_at"] = "2024-03-01T10:00:00Z"
    created["removed_by_inspector_id"] = inspect_level_inspector_id
    assert client.put("/indicator", json=created, headers=headers).status_code == 200


def test_no_plant_access(client: TestClient, indicator_data, indicator_id, plant_id, equipment_id):
    """An inspector without access to the plant gets 403 and does not see the indicator in /all"""
    client.put("/indicator", json=indicator_data)
    headers = _auth_headers(6, "MODIFY")  # external, no access to this plant

    assert client.put("/indicator", json=indicator_data, headers=headers).status_code == 403
    assert client.get(f"/indicator/by_id/{indicator_id}", headers=headers).status_code == 403
    assert client.get(f"/indicator/by_plant_id/{plant_id}", headers=headers).status_code == 403
    assert client.get(f"/indicator/by_equipment_id/{equipment_id}", headers=headers).status_code == 403
    items = client.get("/indicator/all", headers=headers).json()["items"]
    assert all(x["id"] != str(indicator_id) for x in items)
