"""Система возбуждения, Ячейка КРУ 6-10 кВ (распределительные устройства 6-35 кВ)."""

from __future__ import annotations

import re
from typing import Sequence

from .base import (
    DELTA_T_REFERENCE_MAX,
    BaseCategoryChecker,
    Rule,
    diff_ge,
    ge,
    half_nominal_reference_ge,
    nominal_excess_ge_allowed,
    unit_matches,
)
from .metrics import DefectMetrics

# Кабельные муфты: defect_type.short_name
CABLE_JOINT = ("Каб. нак. (ПВХ)", "Каб. нак. (ПЭ)", "Каб. нак. (Резина)")
SWITCHING = re.compile(r"выкл|обмот|тирист|диод|транзистор", re.IGNORECASE)
INSULATION = re.compile(r"изоля|кабель", re.IGNORECASE)


def _insulation_anomaly_ge(m: DefectMetrics, threshold: float) -> bool:
    """Тепловая аномалия кабеля или изолятора на threshold °C и больше."""
    return m.is_thermal_anomaly and unit_matches(INSULATION, m) and ge(m.anomaly_value, threshold)


class Panel635Checker(BaseCategoryChecker):
    equipment_group = "PANEL_6_35"
    equipment_type_prefixes = ("Система возбуждения", "Ячейка КРУ 6-10 кВ")
    group_labels = {
        1: (
            "Дефекты распределительных устройств 6-35 кВ и систем возбуждения "
            "генераторов с превышением значения наибольшей допустимой температуры"
        ),
        2: "Развивающиеся дефекты распределительных устройств 6-35 кВ и систем возбуждения генераторов",
        3: ("Дефекты распределительных устройств 6-35 кВ и систем возбуждения генераторов начальной стадии развития"),
    }

    def group1_rules(self) -> Sequence[Rule]:
        return (
            Rule("1.1", "визуальный дефект", self.has_visual_defect),
            Rule(
                "1.2",
                "max(t_observed, t_sticker) >= t_max",
                lambda m: ge(m.max_temp, m.t_max),
            ),
            Rule(
                "1.3.1",
                "Iраб >= 0.6 Iном и delta_t_with_nominal_current >= t_excess",
                nominal_excess_ge_allowed,
            ),
            Rule(
                "1.3.2",
                "Iраб >= 0.3 Iном и delta_t_reference_with_half_nominal_current >= 30",
                lambda m: half_nominal_reference_ge(m, DELTA_T_REFERENCE_MAX[1]),
            ),
            Rule(
                "1.4",
                "Iраб < 0.3 Iном и (delta_t_reference >= 10 или delta_t_ambient >= 10)",
                lambda m: m.is_low_load and (ge(m.delta_t_reference, 10) or ge(m.delta_t_ambient, 10)),
            ),
            Rule(
                "1.5",
                "кабельная муфта: max(t_observed, t_sticker) >= 70",
                lambda m: m.defect_type_short_name in CABLE_JOINT and ge(m.max_temp, 70),
            ),
            Rule(
                "1.6",
                "выключатель/обмотка/полупроводник: delta_t_reference >= 20",
                lambda m: unit_matches(SWITCHING, m) and ge(m.delta_t_reference, 20),
            ),
            Rule(
                "1.7",
                "тепловая аномалия кабеля/изолятора >= 10",
                lambda m: _insulation_anomaly_ge(m, 10),
            ),
            Rule("1.8", "рост на 20 °C за 3 месяца", self.has_growth_3m),
            Rule("1.9", "требует внимания", self.has_attention_required),
        )

    def group2_rules(self) -> Sequence[Rule]:
        return (
            Rule(
                "2.1",
                "delta_t_reference >= 20 или max(delta_t_ambient, delta_t_ambient_indicator) - t_excess >= 20",
                lambda m: ge(m.delta_t_reference, 20) or diff_ge(m.delta_t_ambient_max, m.t_excess, 20),
            ),
            Rule(
                "2.2",
                "выключатель/обмотка/полупроводник: delta_t_reference >= 10",
                lambda m: unit_matches(SWITCHING, m) and ge(m.delta_t_reference, 10),
            ),
            Rule(
                "2.3",
                "кабельная муфта: max(t_observed, t_sticker) >= 60",
                lambda m: m.defect_type_short_name in CABLE_JOINT and ge(m.max_temp, 60),
            ),
            Rule(
                "2.4",
                "тепловая аномалия кабеля/изолятора >= 5",
                lambda m: _insulation_anomaly_ge(m, 5),
            ),
        )
