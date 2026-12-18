"""Электродвигатели 0,4 кВ и 6-10 кВ."""

from __future__ import annotations

import re
from typing import Callable, Sequence

from .base import BaseCategoryChecker, Rule, ge, unit_matches
from .metrics import DefectMetrics

SLIDING = re.compile(r"скольжен", re.IGNORECASE)
ROLLING = re.compile(r"качен", re.IGNORECASE)
HOUSING = re.compile(r"корпус", re.IGNORECASE)
STATOR = re.compile(r"статор", re.IGNORECASE)


def _bearing(short_name: str, pattern: "re.Pattern[str]", threshold: float) -> Callable[[DefectMetrics], bool]:
    """(тип дефекта == short_name или узел по regex) и max(t_observed, t_sticker) >= threshold.

    Скобки вокруг «или» важны: без них любой дефект этого типа
    попадал бы в группу независимо от температуры.
    """

    def check(m: DefectMetrics) -> bool:
        is_bearing = m.defect_type_short_name == short_name or unit_matches(pattern, m)
        return is_bearing and ge(m.max_temp, threshold)

    return check


def _unit_max_temp(pattern: "re.Pattern[str]", threshold: float) -> Callable[[DefectMetrics], bool]:
    return lambda m: unit_matches(pattern, m) and ge(m.max_temp, threshold)


def _anomaly(threshold: float) -> Callable[[DefectMetrics], bool]:
    return lambda m: m.is_thermal_anomaly and ge(m.anomaly_value, threshold)


class MotorChecker(BaseCategoryChecker):
    equipment_group = "MOTOR"
    equipment_type_prefixes = ("Электродвигатель",)
    group_labels = {
        1: "Дефекты электродвигателей с высоким риском отказа",
        2: "Дефекты электродвигателей с превышением значений наибольшей допустимой температуры",
        3: "Дефекты электродвигателей начальной стадии развития",
    }

    def group1_rules(self) -> Sequence[Rule]:
        return (
            Rule("1.1", "визуальный дефект", self.has_visual_defect),
            Rule("1.2", "подшипник скольжения >= 80", _bearing("Скольжение", SLIDING, 80)),
            Rule("1.3", "подшипник качения >= 110", _bearing("Качение", ROLLING, 110)),
            Rule("1.4", "корпус >= 110", _unit_max_temp(HOUSING, 110)),
            Rule("1.5", "статор >= 95", _unit_max_temp(STATOR, 95)),
            Rule("1.6", "тепловая аномалия поверхности >= 15", _anomaly(15)),
            Rule("1.7", "рост на 20 °C за 3 месяца", self.has_growth_3m),
            Rule("1.8", "требует внимания", self.has_attention_required),
        )

    def group2_rules(self) -> Sequence[Rule]:
        return (
            Rule("2.1", "подшипник скольжения >= 70", _bearing("Скольжение", SLIDING, 70)),
            Rule("2.2", "подшипник качения >= 80", _bearing("Качение", ROLLING, 80)),
            Rule("2.3", "корпус >= 100", _unit_max_temp(HOUSING, 100)),
            Rule("2.4", "статор >= 80", _unit_max_temp(STATOR, 80)),
            Rule("2.5", "тепловая аномалия поверхности >= 10", _anomaly(10)),
        )
