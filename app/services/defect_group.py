"""Defect group (category) of an inspection step"""

from typing import Any, Mapping

from app.models.defect_group import DefectGroupMethod, DefectGroupResponse, TriggeredRule
from app.services.defect_category import DefectMetrics, classify, get_checker

# Без типа дефекта нет t_max, t_excess и short_name: пункты, которые на них опираются, не проверяются
NO_DEFECT_TYPE_COMMENT = (
    "Для полной оценки требуется тип дефекта: без него не проверяются пункты "
    "с наибольшей допустимой температурой (t_max) и допустимым превышением (t_excess)."
)


def determine_defect_group(row: Mapping[str, Any]) -> DefectGroupResponse:
    """Determine defect group by the methodology rules (without 3-month history).

    A step without a defect type is classified too: rules that need t_max, t_excess
    or the defect type short name are not met, all other rules are checked as usual.

    Args:
        row: inspection step fields from DefectGroupRepository.get_input
    """
    metrics = DefectMetrics.from_row(row)  # история за 3 месяца не проверяется
    result = classify(metrics)

    # Только пункты методики выбранного набора правил: у OTHER (нет методики)
    # служебная отметка классификатора в ответ не попадает — список пустой.
    checker = get_checker(metrics.equipment_type_name)
    rules = (*checker.group1_rules(), *checker.group2_rules()) if checker else ()
    descriptions = {rule.code: rule.description for rule in rules}

    return DefectGroupResponse(
        inspection_step_id=row["inspection_step_id"],
        level=result.category,
        method=DefectGroupMethod(result.equipment_group),
        description=result.group_label,
        triggered_rules=[
            TriggeredRule(code=code, description=descriptions[code])
            for code in result.triggered_rules
            if code in descriptions
        ],
        comment=NO_DEFECT_TYPE_COMMENT if row.get("defect_type_id") is None else None,
    )
