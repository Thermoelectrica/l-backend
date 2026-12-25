"""Integration tests for ChecklistTemplate API"""

import json
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.config import settings

OPTIONS = {"options": [{"value": 1, "label": "Норма"}, {"value": "NA", "label": "Неприменимо"}]}


@pytest.fixture
def code():
    """Unique parameter code: parameters are shared by all templates"""
    return f"p_{uuid4().hex}"


async def _execute(sql: str, *args) -> None:
    conn = await asyncpg.connect(settings.get_database_url())
    try:
        await conn.execute(sql, *args)
    finally:
        await conn.close()


def _find_template(client: TestClient, template_id: int, **params) -> dict | None:
    response = client.get("/checklist-template/all", params=params)
    assert response.status_code == 200
    return next((x for x in response.json()["items"] if x["id"] == template_id), None)


async def test_get_all_checklist_templates(client: TestClient, create_checklist_template, code):
    """A template is returned with its items in order, parameters are flattened into items"""
    template_id = await create_checklist_template(
        [(f"{code}_b", "CHOICE", OPTIONS), (f"{code}_a", "DECIMAL", {"min": -50, "max": 150.5, "unit": "°C"})],
        name="Осмотр трансформатора",
        equipment_type_id=1,
    )

    template = _find_template(client, template_id)
    assert template is not None
    assert template["name"] == "Осмотр трансформатора"
    assert template["equipment_type_id"] == 1
    assert template["is_deleted"] is False
    assert template["server_modified_at"]
    assert template["items"] == [
        {
            "code": f"{code}_b",
            "name": f"Label {code}_b",
            "value_type": "CHOICE",
            "config": OPTIONS,
            "sort_order": 1,
            "is_required": False,
            "is_deleted": False,
        },
        {
            "code": f"{code}_a",
            "name": f"Label {code}_a",
            "value_type": "DECIMAL",
            "config": {"min": -50, "max": 150.5, "unit": "°C"},
            "sort_order": 2,
            "is_required": False,
            "is_deleted": False,
        },
    ]


async def test_template_without_items(client: TestClient, create_checklist_template):
    """A template without items is returned with an empty list"""
    template_id = await create_checklist_template([])

    template = _find_template(client, template_id)
    assert template is not None
    assert template["equipment_type_id"] is None
    assert template["items"] == []


async def test_retired_template_and_item_are_returned(client: TestClient, create_checklist_template, code):
    """Retired templates and items stay in the list: old answers still need their labels"""
    template_id = await create_checklist_template([(code, "TEXT", {})])
    await _execute("UPDATE lesiv.checklist_template SET is_deleted = TRUE WHERE id = $1", template_id)
    await _execute(
        "UPDATE lesiv.checklist_template_item SET is_deleted = TRUE WHERE checklist_template_id = $1", template_id
    )

    template = _find_template(client, template_id)
    assert template is not None
    assert template["is_deleted"] is True
    assert [(item["code"], item["is_deleted"]) for item in template["items"]] == [(code, True)]


async def test_modified_since(client: TestClient, create_checklist_template, code):
    """modified_since returns only templates modified later, with all their items"""
    template_id = await create_checklist_template([(code, "TEXT", {})])
    template = _find_template(client, template_id)
    assert template is not None

    assert _find_template(client, template_id, modified_since=template["server_modified_at"]) is None

    await _execute(
        "UPDATE lesiv.checklist_template SET name = 'New', server_modified_at = CURRENT_TIMESTAMP WHERE id = $1",
        template_id,
    )
    updated = _find_template(client, template_id, modified_since=template["server_modified_at"])
    assert updated is not None
    assert updated["name"] == "New"
    assert len(updated["items"]) == 1


@pytest.mark.parametrize(
    "value_type, config",
    [
        ("CHOICE", {}),
        ("CHOICE", {"options": {"1": "Норма"}}),
        ("CHOICE", {"options": [1, 2, 3]}),
        ("CHOICE", {"options": [{"value": 1, "label": "ok"}, {"label": "no value"}]}),
        ("INTEGER", {"min": "0"}),
        ("DECIMAL", {"max": "10"}),
        ("TEXT", []),
    ],
)
async def test_malformed_config_rejected_by_db(client: TestClient, code, value_type, config):
    """Parameters are created by hand-written SQL, so the DB rejects configs that would break validation of answers"""
    with pytest.raises(asyncpg.CheckViolationError):
        await _execute(
            "INSERT INTO lesiv.checklist_parameter (code, name, value_type, config) VALUES ($1, 'x', $2, $3)",
            code,
            value_type,
            json.dumps(config),
        )
