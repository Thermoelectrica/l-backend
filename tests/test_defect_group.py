"""Integration tests for DefectGroup API (GET /defect_group, GET /defect_group_calculation/by_plant_id/{plant_id})
and the app.cli.fill_defect_group_calculation command"""

import subprocess
import sys
from copy import deepcopy
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from app.config import settings
from app.services.auth import AuthService

# Equipment types from V3__init_dictionaries.sql
PANEL_04 = 6  # Щит 0,4 кВ
PANEL_6_35 = 5  # Ячейка КРУ 6-10 кВ
MOTOR_04 = 2  # Электродвигатель 0,4 кВ (в справочнике с пробелом в конце)

# Defect types from V3__init_dictionaries.sql
CONTACT_CU = 5  # Контакт (Cu): t_max 75, t_excess 35
ROLLING_BEARING = 13  # Качение: t_max 100

PUT_BODY_TEMPLATE = {
    "inspector_id": 1,
    "started_at": "2024-01-01T10:00:00Z",
    "completed_at": None,
    "status": "IN_PROGRESS",
    "is_express": False,
    "server_modified_at": "2024-01-01T10:00:00Z",
    "steps": [
        {
            "started_at": "2024-01-01T10:05:00Z",
            "step_number": 1,
            "step_type": "DEFECT_REPORT",
            "defect_id": None,
            "unit_name": "Шина",
            "description": None,
            "is_resolved": None,
            "sticker_type_id": None,
            "t_sticker": None,
            "t_environment": None,
            "t_similar_unit": None,
            "epsilon": 0.95,
            "t_observed": None,
            "measured_current": None,
            "nominal_current": None,
            "defect_type_id": CONTACT_CU,
            "is_sticker_present": None,
            "is_test_ready": True,
            "is_attention_required": False,
            "step_status": None,
            "is_deleted": False,
            "image_links": [],
        }
    ],
}


@pytest.fixture
def inspection_id():
    return uuid4()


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
def step_id():
    return uuid4()


@pytest.fixture
def equipment_type_id():
    """Equipment type of the test equipment; override with @pytest.mark.parametrize"""
    return PANEL_04


@pytest_asyncio.fixture
async def typed_equipment(seed_test_equipment, equipment_id, equipment_type_id):
    """Set equipment_type_id of the seeded test equipment (None — without type)"""
    conn = await asyncpg.connect(settings.get_database_url())
    try:
        await conn.execute(
            "UPDATE lesiv.equipment SET equipment_type_id = $1 WHERE id = $2",
            equipment_type_id,
            equipment_id,
        )
    finally:
        await conn.close()


@pytest.fixture
def inspection_data(inspection_id, equipment_id, step_id, plant_id, facility_id, typed_equipment):
    data = deepcopy(PUT_BODY_TEMPLATE)
    data["id"] = str(inspection_id)
    data["equipment_id"] = str(equipment_id)
    data["steps"][0]["id"] = str(step_id)
    return data


def create_step(client: TestClient, inspection_data, **step_fields):
    inspection_data["steps"][0].update(step_fields)
    response = client.put("/inspection", json=inspection_data)
    assert response.status_code == 200


def get_defect_group(client: TestClient, step_id):
    return client.get("/defect_group", params={"inspection_step_id": str(step_id)})


def rule_codes(data):
    return [rule["code"] for rule in data["triggered_rules"]]


def test_panel_04_over_max_by_30_is_level_1(client: TestClient, inspection_data, step_id):
    """Щит 0,4 кВ: превышение T пред. доп. на 30 °C и более — 1-я группа (п. 1.2)"""
    create_step(client, inspection_data, t_observed=110)

    response = get_defect_group(client, step_id)
    assert response.status_code == 200

    data = response.json()
    assert data["inspection_step_id"] == str(step_id)
    assert data["level"] == 1
    assert data["method"] == "PANEL_04"
    assert data["description"].startswith("Дефекты распределительных устройств 0,4 кВ")
    assert "1.2" in rule_codes(data)
    assert all(rule["description"] for rule in data["triggered_rules"])
    assert data["comment"] is None


def test_panel_04_over_max_is_level_2(client: TestClient, inspection_data, step_id):
    """Щит 0,4 кВ: max(t_observed, t_sticker) >= t_max — 2-я группа (п. 2.1)"""
    create_step(client, inspection_data, t_observed=77)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 2
    assert "2.1" in rule_codes(data)


def test_panel_04_attention_required_is_level_1(client: TestClient, inspection_data, step_id):
    """Отметка «требует внимания» — 1-я группа (п. 1.7)"""
    create_step(client, inspection_data, t_observed=40, is_attention_required=True)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 1
    assert rule_codes(data) == ["1.7"]


def test_panel_04_visual_defect_is_level_1(client: TestClient, inspection_data, step_id):
    """Отметка «визуальный дефект» — 1-я группа (п. 1.1)"""
    create_step(client, inspection_data, t_observed=40, is_visual_defect=True)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 1
    assert rule_codes(data) == ["1.1"]


def test_panel_04_within_norm_is_level_3(client: TestClient, inspection_data, step_id):
    """Ни одно условие не выполнено — 3-я группа без сработавших пунктов"""
    create_step(client, inspection_data, t_observed=50, t_environment=25)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 3
    assert data["description"] == "Дефекты распределительных устройств 0,4 кВ начальной стадии развития"
    assert data["triggered_rules"] == []


@pytest.mark.parametrize("equipment_type_id", [PANEL_6_35])
def test_panel_6_35_over_max_is_level_1(client: TestClient, inspection_data, step_id):
    """Ячейка КРУ 6-10 кВ: max(t_observed, t_sticker) >= t_max — уже 1-я группа (п. 1.2)"""
    create_step(client, inspection_data, t_observed=75)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 1
    assert data["method"] == "PANEL_6_35"
    assert "1.2" in rule_codes(data)


@pytest.mark.parametrize("equipment_type_id", [MOTOR_04])
def test_motor_rolling_bearing_is_level_2(client: TestClient, inspection_data, step_id):
    """Электродвигатель: подшипник качения >= 80 °C — 2-я группа (п. 2.2)"""
    create_step(client, inspection_data, defect_type_id=ROLLING_BEARING, unit_name="ПП", t_sticker="85-90")

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 2
    assert data["method"] == "MOTOR"
    assert data["description"].startswith("Дефекты электродвигателей с превышением значений")
    assert "2.2" in rule_codes(data)


@pytest.mark.parametrize("equipment_type_id", [None])
def test_equipment_without_type_uses_panel_04_rules(client: TestClient, inspection_data, step_id):
    """Оборудование без типа проверяется по правилам Щита 0,4 кВ, но method — OTHER"""
    create_step(client, inspection_data, t_observed=110)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 1
    assert data["method"] == "OTHER"
    assert data["description"].startswith("Дефекты оборудования с превышением")
    assert rule_codes(data) == ["1.2"]


@pytest.mark.parametrize("equipment_type_id", [None])
def test_equipment_without_type_within_norm_is_level_3(client: TestClient, inspection_data, step_id):
    """Оборудование без типа в пределах нормы — 3-я группа, method OTHER"""
    create_step(client, inspection_data, t_observed=50, t_environment=25)

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 3
    assert data["method"] == "OTHER"
    assert data["triggered_rules"] == []


def test_step_without_defect_type_is_classified(client: TestClient, inspection_data, step_id):
    """Шаг без типа дефекта: правила с t_max/t_excess не срабатывают, остальные проверяются"""
    create_step(
        client,
        inspection_data,
        step_type="GENERAL_INSPECTION",
        defect_type_id=None,
        t_observed=110,  # без t_max п. 1.2 / 2.1 не проверить
        is_attention_required=True,
    )

    response = get_defect_group(client, step_id)
    assert response.status_code == 200

    data = response.json()
    assert data["level"] == 1
    assert data["method"] == "PANEL_04"
    assert rule_codes(data) == ["1.7"]
    assert data["comment"].startswith("Для полной оценки требуется тип дефекта")


def test_step_without_defect_type_low_load_is_level_2(client: TestClient, inspection_data, step_id):
    """Шаг без типа дефекта при низкой нагрузке: п. 2.3 по T избыточной считается без t_max"""
    create_step(
        client,
        inspection_data,
        step_type="GENERAL_INSPECTION",
        defect_type_id=None,
        t_observed=40,
        t_similar_unit=28,
        measured_current=10,
        nominal_current=100,
    )

    data = get_defect_group(client, step_id).json()
    assert data["level"] == 2
    assert "2.3" in rule_codes(data)


def test_deleted_step_not_found(client: TestClient, inspection_data, step_id):
    """Удалённый шаг осмотра — 404"""
    create_step(client, inspection_data, t_observed=110, is_deleted=True)

    response = get_defect_group(client, step_id)
    assert response.status_code == 404


def test_nonexistent_step(client: TestClient):
    """Несуществующий шаг осмотра — 404"""
    response = get_defect_group(client, uuid4())
    assert response.status_code == 404
    assert response.json()["detail"] == "Inspection step not found"


def test_missing_inspection_step_id(client: TestClient):
    """Без inspection_step_id — 422"""
    response = client.get("/defect_group")
    assert response.status_code == 422


def get_calculations(client: TestClient, plant_id, **params):
    response = client.get(f"/defect_group_calculation/by_plant_id/{plant_id}", params=params)
    assert response.status_code == 200
    return response.json()


def run_fill_command(*args):
    return subprocess.run(
        [sys.executable, "-m", "app.cli.fill_defect_group_calculation", *map(str, args)],
        capture_output=True,
        text=True,
    )


def test_calculation_saved_on_request(client: TestClient, inspection_data, step_id, plant_id):
    """GET /defect_group сохраняет результат, GET /defect_group_calculation возвращает его"""
    create_step(client, inspection_data, t_observed=110)
    assert get_calculations(client, plant_id) == []

    calculated = get_defect_group(client, step_id).json()

    items = get_calculations(client, plant_id)
    assert len(items) == 1
    assert set(items[0]) == {
        "id",
        "inspection_step_id",
        "plant_id",
        "level",
        "method",
        "description",
        "comment",
        "triggered_rules",
        "server_modified_at",
    }
    assert items[0]["plant_id"] == str(plant_id)
    assert items[0]["triggered_rules"]
    assert {key: items[0][key] for key in calculated} == calculated


def test_calculation_updated_on_changed_result(client: TestClient, inspection_data, step_id, plant_id):
    """Изменившийся результат обновляет ту же строку; фильтр modified_since её возвращает"""
    create_step(client, inspection_data, t_observed=110)
    get_defect_group(client, step_id)
    before = get_calculations(client, plant_id)[0]
    assert before["level"] == 1
    assert get_calculations(client, plant_id, modified_since=before["server_modified_at"]) == []

    inspection_data["server_modified_at"] = client.get(f"/inspection/by_id/{inspection_data['id']}").json()[
        "server_modified_at"
    ]
    create_step(client, inspection_data, t_observed=20, defect_type_id=None)
    get_defect_group(client, step_id)

    items = get_calculations(client, plant_id, modified_since=before["server_modified_at"])
    assert len(items) == 1
    assert items[0]["id"] == before["id"]
    assert items[0]["level"] == 3
    assert items[0]["triggered_rules"] == []
    assert items[0]["comment"]


def test_calculation_not_rewritten_when_unchanged(client: TestClient, inspection_data, step_id, plant_id):
    """Повторный расчёт с тем же результатом не меняет server_modified_at"""
    create_step(client, inspection_data, t_observed=110)
    get_defect_group(client, step_id)
    before = get_calculations(client, plant_id)

    get_defect_group(client, step_id)

    assert get_calculations(client, plant_id) == before


def test_calculations_require_plant_access(client: TestClient, monkeypatch):
    """Без доступа к станции список расчётов недоступен (403)"""
    monkeypatch.setattr(settings, "require_auth", True)
    token = AuthService().create_access_token(1, "test-device", "READ")

    response = client.get(
        f"/defect_group_calculation/by_plant_id/{uuid4()}", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 403


def test_fill_command_calculates_defect_report_steps(client: TestClient, inspection_data, step_id, plant_id):
    """CLI рассчитывает только неудалённые шаги DEFECT_REPORT; повторный запуск не создаёт дублей"""
    template = inspection_data["steps"][0]
    template["t_observed"] = 110
    second_id = str(uuid4())
    inspection_data["steps"] += [
        {**template, "id": second_id, "step_number": 2, "t_observed": 20},
        {**template, "id": str(uuid4()), "step_number": 3, "step_type": "GENERAL_INSPECTION"},
        {**template, "id": str(uuid4()), "step_number": 4, "is_deleted": True},
    ]
    create_step(client, inspection_data)

    for _ in range(2):
        result = run_fill_command(plant_id)
        assert result.returncode == 0, result.stderr
        assert f"{plant_id}: 2 inspection steps calculated" in result.stdout

    levels = {item["inspection_step_id"]: item["level"] for item in get_calculations(client, plant_id)}
    assert levels == {str(step_id): 1, second_id: 3}


def test_fill_command_unknown_plant(client: TestClient, inspection_data, step_id, plant_id):
    """Неизвестная станция — код возврата 1, остальные переданные станции обрабатываются"""
    create_step(client, inspection_data, t_observed=110)
    unknown_id = uuid4()

    result = run_fill_command(unknown_id, plant_id)

    assert result.returncode == 1
    assert f"{unknown_id}: plant not found" in result.stderr
    assert len(get_calculations(client, plant_id)) == 1


def test_fill_command_from_date(client: TestClient, inspection_data, step_id, plant_id):
    """--from-date: рассчитываются только шаги, начатые не раньше указанной даты (граница включается)"""
    template = inspection_data["steps"][0]
    boundary_id = str(uuid4())
    inspection_data["steps"] += [
        {**template, "id": boundary_id, "step_number": 2, "started_at": "2024-02-01T00:00:00Z"},
    ]
    create_step(client, inspection_data, started_at="2024-01-31T23:59:59Z")

    result = run_fill_command(plant_id, "--from-date", "2024-02-01")

    assert result.returncode == 0, result.stderr
    assert f"{plant_id}: 1 inspection steps calculated" in result.stdout
    assert [item["inspection_step_id"] for item in get_calculations(client, plant_id)] == [boundary_id]


def test_fill_command_invalid_from_date(client: TestClient, plant_id):
    """Некорректная дата — ошибка аргументов (код 2)"""
    result = run_fill_command(plant_id, "--from-date", "01.02.2024")

    assert result.returncode == 2
    assert "invalid ISO date" in result.stderr
