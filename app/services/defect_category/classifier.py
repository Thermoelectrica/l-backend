"""Выбор набора правил по типу оборудования."""

from __future__ import annotations

import logging
from typing import Tuple

from .base import BaseCategoryChecker, CategoryResult
from .metrics import DefectMetrics
from .motor import MotorChecker
from .panel_04 import Panel04Checker
from .panel_6_35 import Panel635Checker

logger = logging.getLogger(__name__)

OTHER_GROUP = "OTHER"


class OtherChecker(Panel04Checker):
    """Тип оборудования без своей методики: проверяется по правилам Щита 0,4 кВ,
    но в результате группа OTHER и общие (без «0,4 кВ») названия групп.
    """

    equipment_group = OTHER_GROUP
    equipment_type_prefixes = ()  # выбирается только как запасной вариант в get_checker
    group_labels = {
        1: ("Дефекты оборудования с превышением наибольшей допустимой температуры и требующие повышенного внимания."),
        2: "Дефекты оборудования с превышением наибольшей допустимой температуры",
        3: "Начальная стадия развития дефекта.",
    }


CHECKERS: Tuple[BaseCategoryChecker, ...] = (
    Panel04Checker(),
    Panel635Checker(),
    MotorChecker(),
)
OTHER_CHECKER = OtherChecker()


def get_checker(equipment_type_name: str) -> BaseCategoryChecker:
    """Набор правил по типу оборудования; тип без методики — OtherChecker (правила Щита 0,4 кВ)."""
    for checker in CHECKERS:
        if checker.matches(equipment_type_name):
            return checker
    logger.debug("No defect category methodology for equipment type %r, using OTHER", equipment_type_name)
    return OTHER_CHECKER


def classify(m: DefectMetrics) -> CategoryResult:
    """Группа дефекта по методике выбранного набора правил."""
    return get_checker(m.equipment_type_name).classify(m)
