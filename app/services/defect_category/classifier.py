"""Выбор набора правил по типу оборудования."""

from __future__ import annotations

import logging
from typing import Optional, Tuple

from .base import BaseCategoryChecker, CategoryResult
from .metrics import DefectMetrics
from .motor import MotorChecker
from .panel_04 import Panel04Checker
from .panel_6_35 import Panel635Checker

logger = logging.getLogger(__name__)

CHECKERS: Tuple[BaseCategoryChecker, ...] = (
    Panel04Checker(),
    Panel635Checker(),
    MotorChecker(),
)

OTHER_GROUP = "OTHER"
OTHER_GROUP_LABEL = "Дефекты оборудования, для которого не задана методика классификации."
NO_METHODOLOGY_RULE = "нет методики"


def get_checker(equipment_type_name: str) -> Optional[BaseCategoryChecker]:
    for checker in CHECKERS:
        if checker.matches(equipment_type_name):
            return checker
    return None


def classify(m: DefectMetrics) -> CategoryResult:
    """Группа дефекта по методике. Тип оборудования без методики — 3-я группа."""
    checker = get_checker(m.equipment_type_name)
    if checker is not None:
        return checker.classify(m)
    logger.debug("No defect category methodology for equipment type %r", m.equipment_type_name)
    return CategoryResult(
        category=3,
        equipment_group=OTHER_GROUP,
        group_label=OTHER_GROUP_LABEL,
        triggered_rules=[NO_METHODOLOGY_RULE],
    )
