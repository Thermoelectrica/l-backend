"""DefectGroup models: defect group (category) of an inspection step"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DefectGroupMethod(str, Enum):
    """Set of rules (methodology) chosen by the equipment type"""

    PANEL_04 = "PANEL_04"  # Щит 0,4 кВ
    PANEL_6_35 = "PANEL_6_35"  # Система возбуждения, Ячейка КРУ 6-10 кВ
    MOTOR = "MOTOR"  # Электродвигатель 0,4 кВ / 6-10 кВ
    OTHER = "OTHER"  # Тип оборудования без своей методики: проверяется по правилам Щита 0,4 кВ


class TriggeredRule(BaseModel):
    """Methodology item that put the defect into its group"""

    code: str = Field(description='Пункт методики, например "1.3.2"')
    description: str = Field(description="Условие пункта")


class DefectGroupResponse(BaseModel):
    """Defect group of an inspection step"""

    inspection_step_id: UUID
    level: int = Field(ge=1, le=3, description="Группа дефекта: 1 — наиболее опасная, 3 — начальная стадия")
    method: DefectGroupMethod = Field(description="Набор правил по типу оборудования")
    description: str = Field(description="Название группы для данного типа оборудования")
    triggered_rules: list[TriggeredRule] = Field(
        default_factory=list,
        description="Сработавшие пункты методики; пусто для 3-й группы",
    )
    comment: Optional[str] = Field(
        default=None,
        description="Пояснение к оценке, например что для полной оценки требуется тип дефекта; null — замечаний нет",
    )


class DefectGroupCalculation(DefectGroupResponse):
    """Saved defect group calculation of an inspection step"""

    id: UUID
    plant_id: UUID
    server_modified_at: datetime = Field(description="Когда результат расчёта последний раз изменился")
