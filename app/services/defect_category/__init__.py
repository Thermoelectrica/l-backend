"""Определение категории (группы) дефекта по методике NEW_REPORT_AND_CATEGORY_LOGIC.md.

Копия логики из l-report2/render/services/defect_category (без истории за 3 месяца).
"""

from .base import BaseCategoryChecker, CategoryResult, Rule
from .classifier import OTHER_GROUP, classify, get_checker
from .metrics import DefectMetrics, parse_sticker

__all__ = [
    "OTHER_GROUP",
    "BaseCategoryChecker",
    "CategoryResult",
    "DefectMetrics",
    "Rule",
    "classify",
    "get_checker",
    "parse_sticker",
]
