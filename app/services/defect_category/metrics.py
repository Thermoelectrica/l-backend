"""Входные поля шага осмотра и формулы методики (NEW_REPORT_AND_CATEGORY_LOGIC.md).

Копия l-report2/render/services/defect_category: правила категорий должны совпадать
с отчётами, при изменении методики обновлять оба места.
В l-backend история за 3 месяца не передаётся (history пустой), поэтому
условие «рост на 20 °C за 3 месяца» здесь никогда не срабатывает.

Все величины, для которых не хватает данных, равны ``None``, а не 0:
методика требует, например, считать ``delta_t_ambient`` только при известной
``t_environment``. Правила трактуют ``None`` как «условие не выполнено».
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable, Mapping, Optional, Tuple

THERMAL_ANOMALY = "Тепловая аномалия"

LOW_LOAD_RATIO = 0.3  # Iраб < 0.3 Iном — низкая нагрузка
MEDIUM_LOAD_RATIO = 0.6  # Iраб >= 0.6 Iном — можно приводить к номинальному току

_STICKER_NUMBER = re.compile(r"\d+")


def parse_sticker(value: Any) -> Optional[float]:
    """Показание ТИН: '60-80' -> 60, '> 120' -> 120, пусто -> None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = _STICKER_NUMBER.search(str(value))
    return float(match.group()) if match else None


def _number(value: Any) -> Optional[float]:
    """NUMERIC (Decimal) / int / float -> float, NULL -> None."""
    if value is None or isinstance(value, bool):
        return None
    return float(value)


def _current(value: Any) -> Optional[float]:
    """Ток: 0 и NULL означают «не известен»."""
    number = _number(value)
    return number if number else None


def max_known(*values: Optional[float]) -> Optional[float]:
    """Максимум из известных значений, None если известных нет."""
    known = [v for v in values if v is not None]
    return max(known) if known else None


@dataclass(frozen=True)
class DefectMetrics:
    """Шаг осмотра (строка data.sql или history.sql) и производные величины."""

    equipment_type_name: str = ""
    unit_name: str = ""
    defect_type_short_name: str = ""
    t_observed: Optional[float] = None
    t_sticker: Optional[float] = None
    t_environment: Optional[float] = None
    t_similar_unit: Optional[float] = None
    t_max: Optional[float] = None
    t_excess: Optional[float] = None
    measured_current: Optional[float] = None
    nominal_current: Optional[float] = None
    is_attention_required: bool = False
    is_visual_defect: bool = False
    started_at: Optional[datetime] = None
    # Предыдущие замеры того же узла за 3 месяца (см. history.py)
    history: Tuple["DefectMetrics", ...] = field(default=(), compare=False, repr=False)

    @classmethod
    def from_row(
        cls,
        row: Mapping[str, Any],
        history: Iterable["DefectMetrics"] = (),
    ) -> "DefectMetrics":
        return cls(
            equipment_type_name=row.get("equipment_type_name") or "",
            unit_name=row.get("unit_name") or "",
            defect_type_short_name=row.get("defect_type_short_name") or "",
            t_observed=_number(row.get("t_observed")),
            t_sticker=parse_sticker(row.get("t_sticker")),
            t_environment=_number(row.get("t_environment")),
            t_similar_unit=_number(row.get("t_similar_unit")),
            t_max=_number(row.get("t_max")),
            t_excess=_number(row.get("t_excess")),
            measured_current=_current(row.get("measured_current")),
            nominal_current=_current(row.get("nominal_current")),
            is_attention_required=row.get("is_attention_required") is True,
            is_visual_defect=row.get("is_visual_defect") is True,
            started_at=row.get("started_at"),
            history=tuple(history),
        )

    # ─── Тепловая аномалия ──────────────────────────────────────────────
    @property
    def is_thermal_anomaly(self) -> bool:
        return self.defect_type_short_name == THERMAL_ANOMALY

    @property
    def anomaly_value(self) -> Optional[float]:
        """Для «Тепловой аномалии» инспектор вводит в t_observed величину аномалии."""
        return self.t_observed if self.is_thermal_anomaly else None

    @property
    def t_observed_abs(self) -> Optional[float]:
        """t_observed как абсолютная температура (у аномалии это не температура узла)."""
        return None if self.is_thermal_anomaly else self.t_observed

    # ─── Температуры ────────────────────────────────────────────────────
    @property
    def max_temp(self) -> Optional[float]:
        """max(t_observed, t_sticker)."""
        return max_known(self.t_observed_abs, self.t_sticker)

    @property
    def t_over_max(self) -> Optional[float]:
        """На сколько max(t_observed, t_sticker) превышает t_max (не меньше 0)."""
        if self.max_temp is None or self.t_max is None:
            return None
        return max(self.max_temp - self.t_max, 0.0)

    @property
    def delta_t_ambient(self) -> Optional[float]:
        """T превышения: t_observed - t_environment (только при известной t_environment)."""
        if self.t_observed_abs is None or self.t_environment is None:
            return None
        return self.t_observed_abs - self.t_environment

    @property
    def delta_t_ambient_indicator(self) -> Optional[float]:
        """t_sticker - t_environment, когда ТИН показывает больше тепловизора."""
        if self.t_sticker is None or self.t_environment is None:
            return None
        if self.t_observed_abs is not None and self.t_sticker <= self.t_observed_abs:
            return None
        return self.t_sticker - self.t_environment

    @property
    def delta_t_ambient_max(self) -> Optional[float]:
        """max(delta_t_ambient, delta_t_ambient_indicator)."""
        return max_known(self.delta_t_ambient, self.delta_t_ambient_indicator)

    @property
    def delta_t_reference(self) -> Optional[float]:
        """T избыточная: t_observed - t_similar_unit."""
        if self.t_observed_abs is None or self.t_similar_unit is None:
            return None
        return self.t_observed_abs - self.t_similar_unit

    # ─── Токи ───────────────────────────────────────────────────────────
    @property
    def load_factor(self) -> Optional[float]:
        """Iраб / Iном, None если хотя бы один ток не известен."""
        if self.measured_current is None or self.nominal_current is None:
            return None
        return self.measured_current / self.nominal_current

    @property
    def load_factor_range(self) -> Optional[str]:
        """LOW < 0.3 ≤ MEDIUM < 0.6 ≤ HIGH ≤ 1 < OVERLOAD; None — токи не известны."""
        lf = self.load_factor
        if lf is None:
            return None
        if lf < LOW_LOAD_RATIO:
            return "LOW"
        if lf < MEDIUM_LOAD_RATIO:
            return "MEDIUM"
        if lf <= 1:
            return "HIGH"
        return "OVERLOAD"

    @property
    def is_low_load(self) -> bool:
        """measured_current < 0.3 * nominal_current (False, если токи не известны)."""
        return self.load_factor is not None and self.load_factor < LOW_LOAD_RATIO

    def load_at_least(self, ratio: float) -> bool:
        """measured_current >= ratio * nominal_current (False, если токи не известны)."""
        return self.load_factor is not None and self.load_factor >= ratio

    @property
    def current_margin_ratio(self) -> Optional[float]:
        """Iном / Iраб для приведения к номинальному току.

        Если Iраб >= Iном — считаем Iном = Iраб (коэффициент 1).
        Если одного из токов нет — не считаем (None).
        """
        lf = self.load_factor
        if lf is None:
            return None
        return 1.0 if lf >= 1 else 1.0 / lf

    @property
    def delta_t_with_nominal_current(self) -> Optional[float]:
        """delta_t_ambient * (Iном / Iраб)^2."""
        if self.delta_t_ambient is None or self.current_margin_ratio is None:
            return None
        return self.delta_t_ambient * self.current_margin_ratio**2

    @property
    def delta_t_reference_with_half_nominal_current(self) -> Optional[float]:
        """delta_t_reference * (0.5 * Iном / Iраб)^2."""
        if self.delta_t_reference is None or self.current_margin_ratio is None:
            return None
        return self.delta_t_reference * (0.5 * self.current_margin_ratio) ** 2

    # ─── Рост за 3 месяца ───────────────────────────────────────────────
    @property
    def growth_max_temp_3m(self) -> Optional[float]:
        """Прирост max(t_observed, t_sticker) относительно минимума за 3 месяца."""
        return _growth(self.max_temp, (h.max_temp for h in self.history))

    @property
    def growth_delta_t_nominal_3m(self) -> Optional[float]:
        """Прирост delta_t_with_nominal_current относительно минимума за 3 месяца."""
        return _growth(
            self.delta_t_with_nominal_current,
            (h.delta_t_with_nominal_current for h in self.history),
        )


def _growth(current: Optional[float], past: Iterable[Optional[float]]) -> Optional[float]:
    known = [v for v in past if v is not None]
    if current is None or not known:
        return None
    return current - min(known)
