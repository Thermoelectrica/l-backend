"""Integration tests for checklist state API (latest answers combined from all inspections)"""

from datetime import datetime
from uuid import UUID, uuid4

import asyncpg
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from app.config import settings
from app.services.auth import AuthService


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
def oil_level():
    """Unique parameter code: parameters are shared by all templates"""
    return f"oil_level_{uuid4().hex}"


@pytest.fixture
def locks():
    return f"locks_{uuid4().hex}"


@pytest_asyncio.fixture
async def template_id(
    create_checklist_template, oil_level, locks, plant_id, facility_id, equipment_id, seed_test_equipment
):
    return await create_checklist_template([(oil_level, "CONDITION", {}), (locks, "CONDITION", {})], plant_id)


@pytest.fixture
def put_checklist(client: TestClient, equipment_id, template_id):
    """Factory: save an inspection with one checklist step, started on the given day of January 2024"""

    def _put(day: int, answers: dict, template_id: int = template_id, equipment_id: UUID = equipment_id) -> dict:
        started_at = f"2024-01-{day:02}T10:00:00Z"
        body = {
            "id": str(uuid4()),
            "equipment_id": str(equipment_id),
            "inspector_id": 1,
            "started_at": started_at,
            "status": "COMPLETED",
            "is_express": True,
            "server_modified_at": started_at,
            "steps": [
                {
                    "id": str(uuid4()),
                    "started_at": started_at,
                    "step_number": 1,
                    "step_type": "GENERAL_INSPECTION",
                    "checklist": {"template_id": template_id, "answers": answers},
                }
            ],
        }
        response = client.put("/inspection", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    return _put


def _get_state(client: TestClient, plant_id) -> dict[str, tuple]:
    """Return {code: (value, day of assessment)}"""
    response = client.get(f"/checklist-state/by_plant_id/{plant_id}")
    assert response.status_code == 200
    return {x["code"]: (x["value"], datetime.fromisoformat(x["assessed_at"]).day) for x in response.json()}


def test_empty_state(client: TestClient, plant_id, template_id):
    """A plant without checklist answers has an empty state"""
    response = client.get(f"/checklist-state/by_plant_id/{plant_id}")
    assert response.status_code == 200
    assert response.json() == []


def test_state_item(client: TestClient, plant_id, equipment_id, template_id, oil_level, put_checklist):
    """An item refers to the inspection and the step the answer was taken from"""
    inspection = put_checklist(1, {oil_level: 2})

    items = client.get(f"/checklist-state/by_plant_id/{plant_id}").json()
    assert len(items) == 1
    assert datetime.fromisoformat(items[0].pop("assessed_at")) == datetime.fromisoformat("2024-01-01T10:00:00Z")
    assert items[0] == {
        "equipment_id": str(equipment_id),
        "code": oil_level,
        "value": 2,
        "template_id": template_id,
        "inspection_id": inspection["id"],
        "inspection_step_id": inspection["steps"][0]["id"],
    }


def test_null_and_missing_do_not_hide_earlier_answer(client: TestClient, plant_id, oil_level, locks, put_checklist):
    """A parameter not checked in the latest inspection is taken from an earlier one"""
    put_checklist(1, {oil_level: 2, locks: 1})
    put_checklist(10, {oil_level: None, locks: 2})
    assert _get_state(client, plant_id) == {oil_level: (2, 1), locks: (2, 10)}

    put_checklist(11, {locks: 3})
    assert _get_state(client, plant_id) == {oil_level: (2, 1), locks: (3, 11)}


def test_older_inspection_synced_later_does_not_win(client: TestClient, plant_id, oil_level, locks, put_checklist):
    """The order is by step.started_at, not by the time of synchronization"""
    put_checklist(10, {oil_level: 2})
    put_checklist(5, {oil_level: 1, locks: 1})
    assert _get_state(client, plant_id) == {oil_level: (2, 10), locks: (1, 5)}


@pytest.mark.parametrize("deleted", ["inspection", "step"])
def test_deleted_inspection_or_step_is_ignored(client: TestClient, plant_id, oil_level, put_checklist, deleted):
    """Deleting the latest inspection or its step brings back the previous answer"""
    put_checklist(1, {oil_level: 1})
    latest = put_checklist(2, {oil_level: 2})

    target = latest if deleted == "inspection" else latest["steps"][0]
    target["is_deleted"] = True
    assert client.put("/inspection", json=latest).status_code == 200

    assert _get_state(client, plant_id) == {oil_level: (1, 1)}


async def test_answers_from_different_templates_are_combined(
    client: TestClient, plant_id, oil_level, locks, put_checklist, create_checklist_template
):
    """The same code means the same parameter in every template"""
    other_template_id = await create_checklist_template([(oil_level, "CONDITION", {})], plant_id)
    put_checklist(1, {oil_level: 1, locks: 1})
    put_checklist(2, {oil_level: 2}, template_id=other_template_id)
    assert _get_state(client, plant_id) == {oil_level: (2, 2), locks: (1, 1)}


async def test_text_answer(client: TestClient, plant_id, oil_level, put_checklist, create_checklist_template):
    """A string is returned as is, without JSON quotes"""
    note = f"note_{uuid4().hex}"
    text_template_id = await create_checklist_template([(note, "TEXT", {})], plant_id)
    put_checklist(1, {note: "NA"}, template_id=text_template_id)
    assert _get_state(client, plant_id) == {note: ("NA", 1)}


async def test_state_is_separate_for_equipment(
    client: TestClient, plant_id, facility_id, equipment_id, oil_level, put_checklist
):
    """Every piece of equipment has its own state, deleted equipment is excluded"""
    other_equipment_id = uuid4()
    conn = await asyncpg.connect(settings.get_database_url())
    try:
        await conn.execute(
            "INSERT INTO lesiv.equipment (id, facility_id, parent_id, name, is_container)"
            " VALUES ($1, $2, $2, 'Other Equipment', false)",
            other_equipment_id,
            facility_id,
        )
        put_checklist(1, {oil_level: 1})
        put_checklist(2, {oil_level: 2}, equipment_id=other_equipment_id)

        def _values() -> dict:
            items = client.get(f"/checklist-state/by_plant_id/{plant_id}").json()
            return {x["equipment_id"]: x["value"] for x in items}

        assert _values() == {str(equipment_id): 1, str(other_equipment_id): 2}

        await conn.execute("UPDATE lesiv.equipment SET is_deleted = TRUE WHERE id = $1", other_equipment_id)
        assert _values() == {str(equipment_id): 1}
    finally:
        await conn.close()


def test_no_plant_access(client: TestClient, plant_id, oil_level, put_checklist):
    """An inspector without access to the plant gets 403"""
    put_checklist(1, {oil_level: 1})
    token = AuthService().create_access_token(6, uuid4(), "MODIFY")  # external, no access to this plant
    response = client.get(f"/checklist-state/by_plant_id/{plant_id}", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


async def test_read_level_can_get_state(client: TestClient, plant_id, oil_level, put_checklist, grant_plant_access):
    """READ access level is enough to get the state"""
    put_checklist(1, {oil_level: 1})
    await grant_plant_access(plant_id, 4)
    token = AuthService().create_access_token(4, uuid4(), "READ")
    response = client.get(f"/checklist-state/by_plant_id/{plant_id}", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert [x["value"] for x in response.json()] == [1]
