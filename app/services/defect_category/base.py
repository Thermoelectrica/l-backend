"""Базовый класс проверки категории дефекта."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, ClassVar, Dict, List, Optional, Sequence, Tuple

from .metrics import LOW_LOAD_RATIO, MEDIUM_LOAD_RATIO, DefectMetrics

GROWTH_3M_THRESHOLD = 20  # рост на 20 °C и более за 3 месяца
# delta_t_reference_max_for_category_lvl из методики
DELTA_T_REFERENCE_MAX = {1: 30, 2: 10}


def ge(value: Optional[float], threshold: Optional[float]) -> bool:
    """value >= threshold; если чего-то нет — условие не выполнено."""
    return value is not None and threshold is not None and value >= threshold


def diff_ge(value: Optional[float], base: Optional[float], threshold: float) -> bool:
    """(value - base) >= threshold с учётом None."""
    return value is not None and base is not None and value - base >= threshold


def unit_matches(pattern: "re.Pattern[str]", m: DefectMetrics) -> bool:
    return bool(pattern.search(m.unit_name))


def nominal_excess_ge_allowed(m: DefectMetrics) -> bool:
    """Iраб >= 0.6 Iном и delta_t_with_nominal_current >= t_excess."""
    return m.load_at_least(MEDIUM_LOAD_RATIO) and ge(m.delta_t_with_nominal_current, m.t_excess)


def half_nominal_reference_ge(m: DefectMetrics, threshold: float) -> bool:
    """Iраб >= 0.3 Iном и delta_t_reference_with_half_nominal_current >= threshold."""
    return m.load_at_least(LOW_LOAD_RATIO) and ge(m.delta_t_reference_with_half_nominal_current, threshold)


@dataclass(frozen=True)
class Rule:
    """Одно условие методики: code — номер пункта, например "1.3.2"."""

    code: str
    description: str
    check: Callable[[DefectMetrics], bool]


@dataclass
class CategoryResult:
    category: int  # 1, 2, 3 — группа по методике
    equipment_group: str  # PANEL_04 / PANEL_6_35 / MOTOR / OTHER
    group_label: str
    triggered_rules: List[str] = field(default_factory=list)


class BaseCategoryChecker:
    """Проверяет условия 1-й группы, затем 2-й; ничего не сработало — 3-я.

    Наследник задаёт типы оборудования, метки групп и списки правил.
    В группе проверяются все правила, чтобы в отладке были видны все сработавшие пункты.
    """

    equipment_group: ClassVar[str]
    equipment_type_prefixes: ClassVar[Tuple[str, ...]] = ()
    group_labels: ClassVar[Dict[int, str]]

    def matches(self, equipment_type_name: str) -> bool:
        name = (equipment_type_name or "").strip()
        return any(name.startswith(prefix) for prefix in self.equipment_type_prefixes)

    def group1_rules(self) -> Sequence[Rule]:
        return ()

    def group2_rules(self) -> Sequence[Rule]:
        return ()

    def classify(self, m: DefectMetrics) -> CategoryResult:
        for category, rules in ((1, self.group1_rules()), (2, self.group2_rules())):
            triggered = [rule.code for rule in rules if rule.check(m)]
            if triggered:
                return self._result(category, triggered)
        return self._result(3, [])

    def _result(self, category: int, triggered: List[str]) -> CategoryResult:
        return CategoryResult(
            category=category,
            equipment_group=self.equipment_group,
            group_label=self.group_labels[category],
            triggered_rules=triggered,
        )

    # ─── Общие для всех типов оборудования условия ──────────────────────
    @staticmethod
    def has_visual_defect(m: DefectMetrics) -> bool:
        """Отметка «визуальный дефект» (inspection_step.is_visual_defect)."""
        return m.is_visual_defect

    @staticmethod
    def has_attention_required(m: DefectMetrics) -> bool:
        """Отметка «требует внимания»."""
        return m.is_attention_required

    @staticmethod
    def has_growth_3m(m: DefectMetrics) -> bool:
        """Рост max(t_observed, t_sticker) или delta_t_with_nominal_current на 20 °C за 3 месяца."""
        return ge(m.growth_max_temp_3m, GROWTH_3M_THRESHOLD) or ge(m.growth_delta_t_nominal_3m, GROWTH_3M_THRESHOLD)
