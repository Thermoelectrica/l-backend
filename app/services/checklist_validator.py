"""Validation of checklist answers against their templates"""

from typing import Any

from app.models.checklist_template import ChecklistTemplateItem, ChecklistValueType
from app.models.inspection import ChecklistAnswer, Inspection
from app.repositories.checklist_template import ChecklistTemplateRepository


def _find_range_error(config: dict[str, Any], value: int | float) -> str | None:
    minimum, maximum = config.get("min"), config.get("max")
    if minimum is not None and value < minimum:
        return f"must not be less than {minimum}"
    if maximum is not None and value > maximum:
        return f"must not be greater than {maximum}"
    return None


def _find_answer_error(item: ChecklistTemplateItem, value: ChecklistAnswer) -> str | None:
    """Return a description of the problem, None if the answer is valid"""
    match item.value_type:
        case ChecklistValueType.CHOICE:
            # Types are compared too: in Python 1 == True == 1.0, but these are different answers
            options = [option["value"] for option in item.config["options"]]
            if not any(type(option) is type(value) and option == value for option in options):
                return f"must be one of {options}"
            return None

        # bool is a subclass of int, so it is excluded explicitly
        case ChecklistValueType.INTEGER:
            if not isinstance(value, int) or isinstance(value, bool):
                return "must be an integer"
            return _find_range_error(item.config, value)

        case ChecklistValueType.DECIMAL:
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                return "must be a number"
            return _find_range_error(item.config, value)

        case ChecklistValueType.BOOLEAN:
            return None if isinstance(value, bool) else "must be a boolean"

        case ChecklistValueType.TEXT:
            return None if isinstance(value, str) else "must be a string"


class ChecklistValidator:
    """
    Service to validate checklists of an inspection before saving.

    Only checks that answers can be interpreted. Everything that can legitimately happen while a device
    is offline is accepted, otherwise the inspection would be stuck on it: a retired template or item,
    a template not assigned to the plant or intended for another equipment type, a missing required answer.
    """

    def __init__(self) -> None:
        self.template_repo = ChecklistTemplateRepository()

    async def validate_inspection(self, conn, inspection: Inspection) -> None:
        """
        Validate checklists of all steps that have one.

        Raises:
            ValueError: If the template or a code is unknown, or an answer does not match its parameter
        """
        items_by_template: dict[int, dict[str, ChecklistTemplateItem]] = {}

        for step in inspection.steps:
            if step.checklist is None:
                continue

            template_id = step.checklist.template_id
            if template_id not in items_by_template:
                template = await self.template_repo.get_by_id(conn, template_id)
                if template is None:
                    raise ValueError(f"Checklist template {template_id} not found")
                items_by_template[template_id] = {item.code: item for item in template.items}

            for code, value in step.checklist.answers.items():
                item = items_by_template[template_id].get(code)
                if item is None:
                    raise ValueError(f"Checklist template {template_id} has no parameter '{code}'")
                if value is None:
                    continue
                error = _find_answer_error(item, value)
                if error:
                    raise ValueError(f"Invalid answer for checklist parameter '{code}' in step {step.id}: {error}")
