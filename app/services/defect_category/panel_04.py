"""Щит 0,4 кВ."""

from __future__ import annotations

from typing import Sequence

from .base import (
    DELTA_T_REFERENCE_MAX,
    BaseCategoryChecker,
    Rule,
    diff_ge,
    ge,
)
from .metrics import DefectMetrics


def _low_load_and_any_ge(m: DefectMetrics, threshold: float) -> bool:
    """Iраб < 0.3 Iном и (delta_t_reference >= X или delta_t_ambient >= X).

    delta_t_ambient — только при известной t_environment (иначе он None).
    """
    return m.is_low_load and (ge(m.delta_t_reference, threshold) or ge(m.delta_t_ambient, threshold))


class Panel04Checker(BaseCategoryChecker):
    equipment_group = "PANEL_04"
    equipment_type_prefixes = ("Щит 0,4 кВ",)
    group_labels = {
        1: (
            "Дефекты распределительных устройств 0,4 кВ с превышением наибольшей "
            "допустимой температуры и требующие повышенного внимания."
        ),
        2: ("Дефекты распределительных устройств 0,4 кВ с превышением наибольшей допустимой температуры"),
        3: "Начальная стадия развития дефекта.",
    }

    def group1_rules(self) -> Sequence[Rule]:
        return (
            Rule("1.1", "визуальный дефект", self.has_visual_defect),
            Rule(
                "1.2",  # и 1.4
                "max(t_observed, t_sticker) - t_max >= 30",
                lambda m: diff_ge(m.max_temp, m.t_max, 30),
            ),
            Rule(
                "1.3",
                "delta_t_ambient - t_excess >= 30",
                lambda m: diff_ge(m.delta_t_ambient, m.t_excess, 30),
            ),
            Rule(
                "1.5",
                "Iраб < 0.3 Iном и (delta_t_reference >= 30 или delta_t_ambient >= 30)",
                lambda m: _low_load_and_any_ge(m, 30),
            ),
            Rule("1.6", "рост на 20 °C за 3 месяца", self.has_growth_3m),
            Rule("1.7", "требует внимания", self.has_attention_required),
        )

    def group2_rules(self) -> Sequence[Rule]:
        return (
            Rule(
                "2.1",
                "max(t_observed, t_sticker) >= t_max",
                lambda m: ge(m.max_temp, m.t_max),
            ),
            Rule(
                "2.2",
                "delta_t_with_nominal_current >= t_excess или delta_t_reference_with_half_nominal_current >= 10",
                lambda m: (
                    ge(m.delta_t_with_nominal_current, m.t_excess)
                    or ge(m.delta_t_reference_with_half_nominal_current, DELTA_T_REFERENCE_MAX[2])
                ),
            ),
            Rule(
                "2.3",
                "Iраб < 0.3 Iном и (delta_t_reference >= 10 или delta_t_ambient >= 10)",
                lambda m: _low_load_and_any_ge(m, 10),
            ),
        )
