"""Integration tests for checklists in inspection steps (steps[].checklist of the Inspection API)"""

from uuid import uuid4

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
def codes():
    """Unique parameter codes by type: parameters are shared by all templates"""
    suffix = uuid4().hex
    return {name: f"{name}_{suffix}" for name in ("condition", "integer", "decimal", "boolean", "text")}


@pytest_asyncio.fixture
async def template_id(create_checklist_template, codes, plant_id, facility_id, equipment_id, seed_test_equipment):
    return await create_checklist_template(
        [
            (codes["condition"], "CONDITION", {}),
            (codes["integer"], "INTEGER", {"min": 0, "max": 10}),
            (codes["decimal"], "DECIMAL", {"min": -50, "max": 150.5}),
            (codes["boolean"], "BOOLEAN", {}),
            (codes["text"], "TEXT", {}),
        ],
        plant_id=plant_id,
    )


@pytest.fixture
def inspection_data(equipment_id, template_id, codes):
    return {
        "id": str(uuid4()),
        "equipment_id": str(equipment_id),
        "inspector_id": 1,
        "started_at": "2024-01-01T10:00:00Z",
        "completed_at": "2024-01-01T10:10:00Z",
        "status": "COMPLETED",
        "is_express": True,
        "server_modified_at": "2024-01-01T10:00:00Z",
        "steps": [
            {
                "id": str(uuid4()),
                "started_at": "2024-01-01T10:05:00Z",
                "step_number": 1,
                "step_type": "GENERAL_INSPECTION",
                "description": "Течь масла не обнаружена",
                "image_links": [{"image_id": str(uuid4())}],
                "checklist": {"template_id": template_id, "input_by": "QR", "answers": {codes["condition"]: 2}},
            }
        ],
    }


def _put(client: TestClient, data: dict, **kwargs) -> dict:
    response = client.put("/inspection", json=data, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()


async def _execute(sql: str, *args) -> None:
    conn = await asyncpg.connect(settings.get_database_url())
    try:
        await conn.execute(sql, *args)
    finally:
        await conn.close()


# ============================================================================
# Saving and reading
# ============================================================================


def test_checklist_roundtrip(client: TestClient, inspection_data, template_id, codes, plant_id):
    """Answers of every type are returned unchanged by PUT, by_id and by_plant_id"""
    answers = {
        codes["condition"]: 3,
        codes["integer"]: 10,
        codes["decimal"]: -12.5,
        codes["boolean"]: False,
        codes["text"]: 'Кавычки " и \\ слэш',
    }
    inspection_data["steps"][0]["checklist"]["answers"] = answers
    expected = {"template_id": template_id, "input_by": "QR", "answers": answers}

    created = _put(client, inspection_data)
    by_id = client.get(f"/inspection/by_id/{inspection_data['id']}").json()
    by_plant = client.get(f"/inspection/by_plant_id/{plant_id}").json()

    assert created["is_express"] is True
    for inspection in (created, by_id, by_plant[0]):
        step = inspection["steps"][0]
        assert step["checklist"] == expected
        # 0 == False in Python, so the types are compared separately
        assert {k: type(v) for k, v in step["checklist"]["answers"].items()} == {k: type(v) for k, v in answers.items()}
        assert step["description"] == "Течь масла не обнаружена"
        assert len(step["image_links"]) == 1


def test_step_without_checklist(client: TestClient, inspection_data):
    """An ordinary inspection has checklist = null"""
    del inspection_data["steps"][0]["checklist"]
    assert _put(client, inspection_data)["steps"][0]["checklist"] is None


def test_defaults(client: TestClient, inspection_data, template_id):
    """answers and input_by are optional"""
    inspection_data["steps"][0]["checklist"] = {"template_id": template_id}
    checklist = _put(client, inspection_data)["steps"][0]["checklist"]
    assert checklist == {"template_id": template_id, "input_by": None, "answers": {}}


def test_checklists_belong_to_their_steps(client: TestClient, inspection_data, codes, template_id):
    """Every step keeps its own checklist"""
    first = inspection_data["steps"][0]
    second = {**first, "id": str(uuid4()), "step_number": 2, "image_links": []}
    second["checklist"] = {"template_id": template_id, "input_by": "NFC", "answers": {codes["condition"]: 1}}
    third = {**second, "id": str(uuid4()), "step_number": 3, "checklist": None}
    inspection_data["steps"] = [first, second, third]

    steps = _put(client, inspection_data)["steps"]
    assert steps[0]["checklist"]["answers"] == {codes["condition"]: 2}
    assert steps[1]["checklist"]["answers"] == {codes["condition"]: 1}
    assert steps[2]["checklist"] is None


# ============================================================================
# PUT semantics
# ============================================================================


@pytest.mark.parametrize("explicit_null", [False, True])
@pytest.mark.parametrize("force", [False, True])
def test_missing_checklist_keeps_stored(client: TestClient, inspection_data, codes, explicit_null, force):
    """An older client that does not know the field must not erase the answers"""
    created = _put(client, inspection_data)
    created["steps"][0]["description"] = "Changed by an old client"
    if explicit_null:
        created["steps"][0]["checklist"] = None
    else:
        del created["steps"][0]["checklist"]

    step = _put(client, created, params={"force": force})["steps"][0]
    assert step["description"] == "Changed by an old client"
    assert step["checklist"]["answers"] == {codes["condition"]: 2}
    assert step["checklist"]["input_by"] == "QR"


def test_sent_checklist_replaces_stored(client: TestClient, inspection_data, codes, template_id):
    """A checklist that is sent replaces the stored one completely: missing codes are removed"""
    created = _put(client, inspection_data)
    created["steps"][0]["checklist"] = {"template_id": template_id, "answers": {codes["integer"]: 5}}

    updated = _put(client, created)
    expected = {"template_id": template_id, "input_by": None, "answers": {codes["integer"]: 5}}
    assert updated["steps"][0]["checklist"] == expected

    updated["steps"][0]["checklist"]["answers"] = {}
    assert _put(client, updated)["steps"][0]["checklist"]["answers"] == {}


def test_concurrent_modification_keeps_answers(client: TestClient, inspection_data, codes):
    """The checklist is covered by the inspection version: a stale PUT gets 409, force overwrites"""
    created = _put(client, inspection_data)
    created["server_modified_at"] = "2024-01-01T10:00:00Z"
    created["steps"][0]["checklist"]["answers"] = {codes["condition"]: 1}

    response = client.put("/inspection", json=created)
    assert response.status_code == 409
    stored = client.get(f"/inspection/by_id/{created['id']}").json()
    assert stored["steps"][0]["checklist"]["answers"] == {codes["condition"]: 2}

    forced = _put(client, created, params={"force": True})
    assert forced["steps"][0]["checklist"]["answers"] == {codes["condition"]: 1}


# ============================================================================
# Validation
# ============================================================================


@pytest.mark.parametrize(
    "parameter, value",
    [
        ("condition", 0),
        ("condition", 4),
        ("condition", "1"),
        ("condition", True),
        ("condition", 1.0),
        ("integer", 2.0),
        ("integer", "2"),
        ("integer", True),
        ("integer", -1),
        ("integer", 11),
        ("decimal", "1.5"),
        ("decimal", False),
        ("decimal", -50.1),
        ("decimal", 151),
        ("boolean", 1),
        ("boolean", "true"),
        ("text", 1),
        ("text", False),
    ],
)
def test_invalid_answer_rejected(client: TestClient, inspection_data, codes, parameter, value):
    """An answer that does not match its parameter is rejected with 400 and nothing is saved"""
    inspection_data["steps"][0]["checklist"]["answers"] = {codes[parameter]: value}
    response = client.put("/inspection", json=inspection_data)
    assert response.status_code == 400
    assert codes[parameter] in response.json()["detail"]
    assert client.get(f"/inspection/by_id/{inspection_data['id']}").status_code == 404


@pytest.mark.parametrize(
    "parameter, value",
    [
        ("condition", 1),
        ("condition", 3),
        ("condition", None),
        ("integer", 0),
        ("integer", 10),
        ("decimal", -50),
        ("decimal", 150.5),
        ("decimal", 7),
    ],
)
def test_boundary_answers_accepted(client: TestClient, inspection_data, codes, parameter, value):
    """Range limits are inclusive, a decimal can be sent without a fraction, null is always allowed"""
    inspection_data["steps"][0]["checklist"]["answers"] = {codes[parameter]: value}
    assert _put(client, inspection_data)["steps"][0]["checklist"]["answers"] == {codes[parameter]: value}


def test_unknown_template_rejected(client: TestClient, inspection_data):
    """An unknown template is rejected with 400"""
    inspection_data["steps"][0]["checklist"]["template_id"] = 2147483647
    response = client.put("/inspection", json=inspection_data)
    assert response.status_code == 400
    assert "2147483647" in response.json()["detail"]


@pytest.mark.parametrize("value", [1, None])
def test_unknown_code_rejected(client: TestClient, inspection_data, value):
    """A code that is not in the template is rejected with 400"""
    inspection_data["steps"][0]["checklist"]["answers"] = {"no_such_code": value}
    response = client.put("/inspection", json=inspection_data)
    assert response.status_code == 400
    assert "no_such_code" in response.json()["detail"]


@pytest.mark.parametrize(
    "change",
    [
        {"answers": {"x": [1]}},
        {"answers": {"x": {"a": 1}}},
        {"input_by": "VOICE"},
        {"template_id": None},
        {"template_id": 2**31},
    ],
)
def test_malformed_checklist_rejected(client: TestClient, inspection_data, change):
    """Nested answers, an unknown input_by and an impossible template_id are rejected with 422"""
    inspection_data["steps"][0]["checklist"].update(change)
    response = client.put("/inspection", json=inspection_data)
    assert response.status_code == 422
    assert response.json()["type"] == "request_validation_error"


async def test_retired_and_unassigned_template_accepted(
    client: TestClient, inspection_data, template_id, plant_id, codes
):
    """An inspection made offline is accepted after the template was retired and unassigned from the plant"""
    await _execute("DELETE FROM lesiv.plant_checklist_template WHERE plant_id = $1", plant_id)
    await _execute(
        "UPDATE lesiv.checklist_template SET is_deleted = TRUE, equipment_type_id = 1 WHERE id = $1", template_id
    )
    await _execute(
        "UPDATE lesiv.checklist_template_item SET is_deleted = TRUE, is_required = TRUE"
        " WHERE checklist_template_id = $1",
        template_id,
    )
    assert _put(client, inspection_data)["steps"][0]["checklist"]["answers"] == {codes["condition"]: 2}


# ============================================================================
# Permissions
# ============================================================================


def test_read_level_cannot_save_checklist(client: TestClient, inspection_data):
    """READ access level cannot save an inspection with a checklist"""
    token = AuthService().create_access_token(4, uuid4(), "READ")
    response = client.put("/inspection", json=inspection_data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
