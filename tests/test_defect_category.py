"""Unit tests for the defect category rules (app.services.defect_category)"""

import pytest

from app.services.defect_category import DefectMetrics, classify

PANEL_04 = "Щит 0,4 кВ"
PANEL_6_35 = "Ячейка КРУ 6-10 кВ"
MOTOR = "Электродвигатель 0,4 кВ"


def row(**overrides):
    base = {
        "equipment_type_name": PANEL_04,
        "unit_name": "Шина",
        "defect_type_short_name": "Контакт (Cu)",
        "t_max": 75,
        "t_excess": 35,
    }
    return {**base, **overrides}


def categorize(data):
    result = classify(DefectMetrics.from_row(data))
    return result.category, result.triggered_rules


def currents(measured, nominal=100):
    return {"measured_current": measured, "nominal_current": nominal}


@pytest.mark.parametrize(
    "data, expected",
    [
        # 2.2.1: от 0.6 Iном, 13 / 0.6^2 = 36.1 >= t_excess
        (row(t_observed=38, t_environment=25, **currents(60)), (2, ["2.2.1"])),
        (row(t_observed=45, t_environment=25, **currents(50)), (3, [])),
        # 2.2.2: от 0.3 Iном, порог 30 °C (при 0.5 Iном коэффициент 1)
        (row(t_observed=60, t_similar_unit=30, **currents(50)), (2, ["2.2.2"])),
        (row(t_observed=60, t_similar_unit=31, **currents(50)), (3, [])),
        (row(t_observed=45, t_similar_unit=34, **currents(30)), (2, ["2.2.2"])),
        (row(t_observed=45, t_similar_unit=40, **currents(20)), (3, [])),
    ],
)
def test_panel_04_load_thresholds(data, expected):
    assert categorize(data) == expected


@pytest.mark.parametrize(
    "data, expected",
    [
        (row(t_observed=70, t_environment=25, **currents(80)), (1, ["1.3.1"])),
        (row(t_observed=60, t_similar_unit=30, **currents(50)), (1, ["1.3.2"])),
        # Кабельная муфта определяется по типу дефекта, а не по названию узла
        (row(defect_type_short_name="Каб. нак. (ПЭ)", t_observed=70, t_max=90), (1, ["1.5"])),
        (row(defect_type_short_name="Каб. нак. (ПВХ)", t_observed=60, t_max=70), (2, ["2.3"])),
        (row(unit_name="Кабельный наконечник", t_observed=70), (3, [])),
        # 2.1 — для любого узла: T избыточная >= 20 или превышение сверх t_excess на 20
        (row(t_observed=50, t_similar_unit=30), (2, ["2.1"])),
        (row(t_observed=50, t_similar_unit=31), (3, [])),
        (row(t_observed=65, t_environment=10), (2, ["2.1"])),
        (row(t_observed=64, t_environment=10), (3, [])),
        (row(t_observed=50, t_sticker="70-80", t_environment=10), (2, ["2.1"])),
    ],
)
def test_panel_6_35_rules(data, expected):
    assert categorize({**data, "equipment_type_name": PANEL_6_35}) == expected


@pytest.mark.parametrize("equipment_type_name", [PANEL_04, PANEL_6_35])
@pytest.mark.parametrize(
    "known", [{}, {"measured_current": 80}, {"nominal_current": 100}, {"measured_current": 0, "nominal_current": 100}]
)
def test_missing_current_disables_recalculation(equipment_type_name, known):
    """Одного из токов нет — приведённые температуры не считаются, правила с ними не срабатывают"""
    data = row(equipment_type_name=equipment_type_name, t_observed=70, t_environment=25, t_similar_unit=55, **known)
    metrics = DefectMetrics.from_row(data)
    assert metrics.current_margin_ratio is None
    assert metrics.delta_t_with_nominal_current is None
    assert metrics.delta_t_reference_with_half_nominal_current is None
    assert categorize(data) == (3, [])


def test_over_nominal_current_means_ratio_one():
    metrics = DefectMetrics.from_row(row(t_observed=45, t_environment=25, **currents(120)))
    assert metrics.delta_t_with_nominal_current == 20
