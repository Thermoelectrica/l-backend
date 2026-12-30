"""Integration tests for the indicator inspection API (checks of aqua, dust and oil indicators)"""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.services.auth import AuthService

PUT_BODY_TEMPLATE = {
    "inspector_id": 1,
    "inspected_at": "2024-01-02T10:00:00Z",
    "is_triggered": False,
    "dust_percent": None,
    "comment": "Без замечаний",
    "is_deleted": False,
    "server_modified_at": "2024-01-02T10:00:00Z",
    "image_links": [],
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
def inspection_id():
    return uuid4()


@pytest.fixture
def create_indicator(client: TestClient, plant_id, facility_id, equipment_id, seed_test_equipment):
    """Factory: install an indicator on the test equipment, returns the stored indicator"""

    def _create(indicator_type: str, **fields) -> dict:
        body = {
            "id": str(uuid4()),
            "equipment_id": str(equipment_id),
            "indicator_type": indicator_type,
            "qr_code": f"{indicator_type}-1",
            "installed_at": "2024-01-01T10:00:00Z",
            "installed_by_inspector_id": 1,
            "server_modified_at": "2024-01-01T10:00:00Z",
            **fields,
        }
        response = client.put("/indicator", json=body)
        assert response.status_code == 200
        return response.json()

    return _create


@pytest.fixture
def aqua_data(inspection_id, create_indicator):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(inspection_id)
    data["indicator_id"] = create_indicator("AQUA")["id"]
    return data


@pytest.fixture
def dust_data(inspection_id, create_indicator):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(inspection_id)
    data["indicator_id"] = create_indicator("DUST")["id"]
    data["is_triggered"] = None
    data["dust_percent"] = 40
    return data


@pytest.fixture
def oil_data(inspection_id, create_indicator):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(inspection_id)
    data["indicator_id"] = create_indicator("OIL")["id"]
    return data


def _auth_headers(inspector_id: int, access_level: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {AuthService().create_access_token(inspector_id, uuid4(), access_level)}"}


# ============================================================================
# CRUD
# ============================================================================


@pytest.mark.parametrize("is_triggered", [True, False])
def test_create_aqua_inspection(client: TestClient, aqua_data, inspection_id, is_triggered):
    """A check of an aqua indicator stores whether it is triggered. The seeded plant is not claimed"""
    aqua_data["is_triggered"] = is_triggered
    response = client.put("/indicator-inspection", json=aqua_data)
    assert response.status_code == 200

    data = response.json()
    assert data["id"] == str(inspection_id)
    assert data["indicator_id"] == aqua_data["indicator_id"]
    assert data["inspector_id"] == 1
    assert datetime.fromisoformat(data["inspected_at"]) == datetime(2024, 1, 2, 10, 0, tzinfo=timezone.utc)
    assert data["is_triggered"] is is_triggered
    assert data["dust_percent"] is None
    assert data["comment"] == "Без замечаний"
    assert data["is_deleted"] is False
    assert data["image_links"] == []
    assert data["server_modified_at"] != aqua_data["server_modified_at"]

    stored = client.get(f"/indicator-inspection/by_id/{inspection_id}")
    assert stored.status_code == 200
    assert stored.json() == data


@pytest.mark.parametrize("dust_percent", [0, 40, 100])
def test_create_dust_inspection(client: TestClient, dust_data, inspection_id, dust_percent):
    """A check of a dust indicator stores a percentage, both ends of the range included"""
    dust_data["dust_percent"] = dust_percent
    response = client.put("/indicator-inspection", json=dust_data)
    assert response.status_code == 200
    assert response.json()["dust_percent"] == dust_percent
    assert response.json()["is_triggered"] is None

    stored = client.get(f"/indicator-inspection/by_id/{inspection_id}").json()
    assert stored["dust_percent"] == dust_percent


@pytest.mark.parametrize("is_triggered", [True, False])
def test_create_oil_inspection(client: TestClient, oil_data, inspection_id, is_triggered):
    """A check of an oil indicator stores whether it is triggered, same as aqua"""
    oil_data["is_triggered"] = is_triggered
    response = client.put("/indicator-inspection", json=oil_data)
    assert response.status_code == 200
    assert response.json()["is_triggered"] is is_triggered
    assert response.json()["dust_percent"] is None

    stored = client.get(f"/indicator-inspection/by_id/{inspection_id}")
    assert stored.status_code == 200
    assert stored.json() == response.json()


def test_get_nonexistent_inspection(client: TestClient):
    """GET /by_id for an unknown ID returns 404"""
    response = client.get(f"/indicator-inspection/by_id/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Indicator inspection not found"


def test_update_inspection(client: TestClient, dust_data):
    """Updating with the current server_modified_at succeeds and moves the timestamp"""
    created = client.put("/indicator-inspection", json=dust_data).json()

    created["dust_percent"] = 55
    created["comment"] = None
    response = client.put("/indicator-inspection", json=created)
    assert response.status_code == 200
    data = response.json()
    assert data["dust_percent"] == 55
    assert data["comment"] is None
    assert data["server_modified_at"] != created["server_modified_at"]


def test_logical_delete_inspection(client: TestClient, aqua_data, inspection_id, plant_id):
    """is_deleted=true is stored, and the inspection is still returned to clients"""
    created = client.put("/indicator-inspection", json=aqua_data).json()

    created["is_deleted"] = True
    assert client.put("/indicator-inspection", json=created).status_code == 200

    assert client.get(f"/indicator-inspection/by_id/{inspection_id}").json()["is_deleted"] is True
    items = client.get(f"/indicator-inspection/by_plant_id/{plant_id}").json()
    assert [(x["id"], x["is_deleted"]) for x in items] == [(str(inspection_id), True)]


# ============================================================================
# History
# ============================================================================


def test_history_after_replacement(client: TestClient, dust_data, create_indicator, equipment_id):
    """Equipment history has the checks of the replaced and of the new indicator, newest first by device time"""
    new_indicator = create_indicator("DUST", installed_at="2024-02-01T10:00:00Z")
    new_check = {
        **dust_data,
        "id": str(uuid4()),
        "indicator_id": new_indicator["id"],
        "inspected_at": "2024-02-02T10:00:00Z",
        "dust_percent": 0,
    }
    assert client.put("/indicator-inspection", json=new_check).status_code == 200
    # The check of the replaced indicator arrives late from an offline device
    assert client.put("/indicator-inspection", json=dust_data).status_code == 200

    response = client.get(f"/indicator-inspection/by_equipment_id/{equipment_id}")
    assert response.status_code == 200
    assert [(x["indicator_id"], x["dust_percent"]) for x in response.json()] == [
        (new_indicator["id"], 0),
        (dust_data["indicator_id"], 40),
    ]


def test_late_check_of_removed_indicator(client: TestClient, aqua_data, create_indicator):
    """A check of an indicator that is already removed is accepted: the device could have been offline"""
    removed = create_indicator("AQUA", removed_at="2024-03-01T10:00:00Z", removed_by_inspector_id=1)
    aqua_data["indicator_id"] = removed["id"]
    assert client.put("/indicator-inspection", json=aqua_data).status_code == 200


async def test_last_inspection_date_not_changed(client: TestClient, aqua_data, equipment_id):
    """A check of an indicator does not count as an inspection of the equipment"""
    assert client.put("/indicator-inspection", json=aqua_data).status_code == 200

    conn = await asyncpg.connect(settings.get_database_url())
    try:
        row = await conn.fetchrow(
            "SELECT last_inspection_date FROM lesiv.equipment_detailed_view WHERE id = $1", equipment_id
        )
    finally:
        await conn.close()
    assert row is not None
    assert row["last_inspection_date"] is None


# ============================================================================
# Optimistic locking
# ============================================================================


def test_concurrent_modification_detected(client: TestClient, aqua_data):
    """A stale server_modified_at is rejected with 409, force=true overwrites"""
    client.put("/indicator-inspection", json=aqua_data)

    aqua_data["is_triggered"] = True
    response = client.put("/indicator-inspection?force=false", json=aqua_data)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["type"] == "conflict"
    assert detail["message"] == "IndicatorInspection was modified by another client"
    assert detail["conflicts"][0]["field"] == "server_modified_at"

    response = client.put("/indicator-inspection?force=true", json=aqua_data)
    assert response.status_code == 200
    assert response.json()["is_triggered"] is True


# ============================================================================
# Image links
# ============================================================================


def test_image_links_sync(client: TestClient, aqua_data, plant_id, equipment_id):
    """Links missing from the request become tombstones, re-adding revives them, lists return the links"""
    image_1, image_2 = str(uuid4()), str(uuid4())

    def links(inspection: dict) -> dict[str, bool]:
        return {link["image_id"]: link["is_deleted"] for link in inspection["image_links"]}

    aqua_data["image_links"] = [{"image_id": image_1}, {"image_id": image_2}]
    created = client.put("/indicator-inspection", json=aqua_data).json()
    assert links(created) == {image_1: False, image_2: False}

    created["image_links"] = [{"image_id": image_1}]
    updated = client.put("/indicator-inspection", json=created).json()
    assert links(updated) == {image_1: False, image_2: True}

    for path in (f"by_plant_id/{plant_id}", f"by_equipment_id/{equipment_id}"):
        assert client.get(f"/indicator-inspection/{path}").json() == [updated]

    updated["image_links"] = [{"image_id": image_1}, {"image_id": image_2}]
    revived = client.put("/indicator-inspection", json=updated).json()
    assert links(revived) == {image_1: False, image_2: False}


# ============================================================================
# Lists
# ============================================================================


def test_get_by_plant_id(client: TestClient, aqua_data, plant_id):
    """GET /by_plant_id returns a bare list and honours modified_since (strictly greater)"""
    created = client.put("/indicator-inspection", json=aqua_data).json()

    response = client.get(f"/indicator-inspection/by_plant_id/{plant_id}")
    assert response.status_code == 200
    assert response.json() == [created]

    params = {"modified_since": created["server_modified_at"]}
    assert client.get(f"/indicator-inspection/by_plant_id/{plant_id}", params=params).json() == []

    updated = client.put("/indicator-inspection", json=created).json()
    assert client.get(f"/indicator-inspection/by_plant_id/{plant_id}", params=params).json() == [updated]


def test_get_by_plant_id_other_plant(client: TestClient, aqua_data):
    """Inspections of one plant are not returned for another plant"""
    client.put("/indicator-inspection", json=aqua_data)

    response = client.get(f"/indicator-inspection/by_plant_id/{uuid4()}")
    assert response.status_code == 200
    assert response.json() == []


def test_get_by_unknown_equipment_id(client: TestClient):
    """GET /by_equipment_id returns 404 for unknown equipment"""
    response = client.get(f"/indicator-inspection/by_equipment_id/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Equipment not found"


def test_get_all(client: TestClient, dust_data, inspection_id):
    """GET /all returns lightweight items in {'items': [...]} and honours modified_since"""
    created = client.put("/indicator-inspection", json=dust_data).json()

    response = client.get("/indicator-inspection/all")
    assert response.status_code == 200
    item = next((x for x in response.json()["items"] if x["id"] == str(inspection_id)), None)
    assert item is not None
    assert item["dust_percent"] == 40
    assert "image_links" not in item and "comment" not in item

    response = client.get("/indicator-inspection/all", params={"modified_since": created["server_modified_at"]})
    assert all(x["id"] != str(inspection_id) for x in response.json()["items"])


# ============================================================================
# Validation
# ============================================================================


def test_reading_must_match_aqua(client: TestClient, aqua_data):
    """A dust reading for an aqua indicator is rejected with 400"""
    aqua_data.update({"is_triggered": None, "dust_percent": 40})
    response = client.put("/indicator-inspection", json=aqua_data)
    assert response.status_code == 400
    assert response.json()["detail"] == "is_triggered is required for AQUA indicators"


def test_reading_must_match_dust(client: TestClient, dust_data):
    """An aqua reading for a dust indicator is rejected with 400"""
    dust_data.update({"is_triggered": False, "dust_percent": None})
    response = client.put("/indicator-inspection", json=dust_data)
    assert response.status_code == 400
    assert response.json()["detail"] == "dust_percent is required for DUST indicators"


def test_reading_must_match_oil(client: TestClient, oil_data):
    """A dust reading for an oil indicator is rejected with 400"""
    oil_data.update({"is_triggered": None, "dust_percent": 40})
    response = client.put("/indicator-inspection", json=oil_data)
    assert response.status_code == 400
    assert response.json()["detail"] == "is_triggered is required for OIL indicators"


@pytest.mark.parametrize(
    "reading",
    [
        {"is_triggered": None, "dust_percent": None},
        {"is_triggered": True, "dust_percent": 40},
        {"dust_percent": -1},
        {"dust_percent": 101},
        {"dust_percent": 40.5},
    ],
)
def test_invalid_reading_rejected(client: TestClient, dust_data, reading):
    """No reading, two readings and a percentage out of range or not whole are rejected with 422"""
    dust_data.update(reading)
    response = client.put("/indicator-inspection", json=dust_data)
    assert response.status_code == 422
    assert response.json()["type"] == "request_validation_error"


def test_unknown_indicator_rejected(client: TestClient, aqua_data):
    """PUT with an unknown indicator_id returns 400"""
    aqua_data["indicator_id"] = str(uuid4())
    response = client.put("/indicator-inspection", json=aqua_data)
    assert response.status_code == 400
    assert "not found" in response.json()["detail"]


def test_unknown_inspector_rejected(client: TestClient, aqua_data):
    """PUT with an unknown inspector_id is rejected by the FK"""
    aqua_data["inspector_id"] = 999999
    response = client.put("/indicator-inspection", json=aqua_data)
    assert response.status_code == 400
    assert response.json()["type"] == "foreign_key_violation"


@pytest.mark.parametrize("force", ["false", "true"])
def test_indicator_cannot_be_changed(client: TestClient, aqua_data, create_indicator, force):
    """An inspection cannot be moved to another indicator, regardless of force"""
    created = client.put("/indicator-inspection", json=aqua_data).json()

    created["indicator_id"] = create_indicator("AQUA")["id"]
    response = client.put(f"/indicator-inspection?force={force}", json=created)
    assert response.status_code == 400
    assert "Cannot change indicator_id" in response.json()["detail"]


# ============================================================================
# Permissions
# ============================================================================


async def test_read_level_cannot_put(client: TestClient, aqua_data, plant_id, grant_plant_access):
    """READ level can read inspections of an accessible plant but cannot create them"""
    await grant_plant_access(plant_id, 4)
    headers = _auth_headers(4, "READ")

    assert client.get(f"/indicator-inspection/by_plant_id/{plant_id}", headers=headers).status_code == 200
    response = client.put("/indicator-inspection", json=aqua_data, headers=headers)
    assert response.status_code == 403
    assert "Access level INSPECT required" in response.json()["detail"]


def test_inspect_level_can_put(client: TestClient, aqua_data, inspect_level_inspector_id):
    """INSPECT level is enough to check an indicator, without a claim"""
    headers = _auth_headers(inspect_level_inspector_id, "INSPECT")
    aqua_data["inspector_id"] = inspect_level_inspector_id

    response = client.put("/indicator-inspection", json=aqua_data, headers=headers)
    assert response.status_code == 200
    assert response.json()["inspector_id"] == inspect_level_inspector_id


def test_no_plant_access(client: TestClient, aqua_data, inspection_id, plant_id, equipment_id):
    """An inspector without access to the plant gets 403 and does not see the inspection in /all"""
    client.put("/indicator-inspection", json=aqua_data)
    headers = _auth_headers(6, "MODIFY")  # external, no access to this plant

    assert client.put("/indicator-inspection", json=aqua_data, headers=headers).status_code == 403
    assert client.get(f"/indicator-inspection/by_id/{inspection_id}", headers=headers).status_code == 403
    assert client.get(f"/indicator-inspection/by_plant_id/{plant_id}", headers=headers).status_code == 403
    assert client.get(f"/indicator-inspection/by_equipment_id/{equipment_id}", headers=headers).status_code == 403
    items = client.get("/indicator-inspection/all", headers=headers).json()["items"]
    assert all(x["id"] != str(inspection_id) for x in items)
