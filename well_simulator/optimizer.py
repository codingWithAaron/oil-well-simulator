"""Finds the best pump settings that stay inside every operating limit."""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from .models import (
    Economics,
    Numeric,
    OperatingPoint,
    Well,
    WellPerformance,
    WellSnapshot,
)
from .physics import solve

# Settings to search, in steps small enough to matter and large enough to set.
SPEEDS_HZ = np.arange(35.0, 65.5, 0.5)
TUBING_PRESSURES_PSI = np.arange(80.0, 510.0, 10.0)

# Outside this flow range the pump wears quickly from excess thrust.
MIN_PUMP_FLOW_RATIO = 0.36
MAX_PUMP_FLOW_RATIO = 0.81

# Gains smaller than this fraction are not worth a field change.
MIN_WORTHWHILE_GAIN = 0.02

# Oil rates within this fraction of the best are treated as equally good.
TIE_TOLERANCE = 0.005

HOURS_PER_DAY = 24
KW_PER_HP = 0.7457


class Objective(StrEnum):
    """What the optimizer should maximize."""

    OIL = "Oil rate"
    NET_VALUE = "Net daily value"


class Status(StrEnum):
    """How urgently a well needs an engineer's attention."""

    LIMIT_EXCEEDED = "Limit exceeded"
    OPPORTUNITY = "Opportunity"
    ON_TARGET = "On target"


@dataclass(frozen=True)
class OperatingGrid:
    """Performance and limit margins over every searched setting.

    Arrays are indexed [tubing pressure, speed].
    """

    performance: WellPerformance
    margins: dict[str, np.ndarray]


@dataclass(frozen=True)
class Assessment:
    """Everything the interface needs to know about one well."""

    snapshot: WellSnapshot
    grid: OperatingGrid
    current_performance: WellPerformance
    exceeded_limits: list[str]
    recommended: OperatingPoint | None  # None when no setting is within limits
    recommended_performance: WellPerformance | None
    status: Status

    @property
    def oil_gain_bpd(self) -> float:
        """Oil change from following the recommendation (can be negative)."""
        if self.recommended_performance is None:
            return 0.0
        return float(
            self.recommended_performance.oil_rate_bpd
            - self.current_performance.oil_rate_bpd
        )


def assess_well(
    snapshot: WellSnapshot, objective: Objective, economics: Economics
) -> Assessment:
    """Evaluate the current settings and recommend better ones."""
    well = snapshot.well
    grid = build_grid(well)
    current_performance = solve(well, snapshot.current)
    exceeded = exceeded_limits(well, current_performance)

    recommended = find_best_point(grid, objective, economics)
    recommended_performance = solve(well, recommended) if recommended else None

    if exceeded:
        status = Status.LIMIT_EXCEEDED
    elif recommended_performance is not None and _is_worthwhile(
        objective_value(current_performance, objective, economics),
        objective_value(recommended_performance, objective, economics),
    ):
        status = Status.OPPORTUNITY
    else:
        status = Status.ON_TARGET

    return Assessment(
        snapshot=snapshot,
        grid=grid,
        current_performance=current_performance,
        exceeded_limits=exceeded,
        recommended=recommended,
        recommended_performance=recommended_performance,
        status=status,
    )


def build_grid(well: Well) -> OperatingGrid:
    """Solve the well at every combination of speed and tubing pressure."""
    speeds, pressures = np.meshgrid(SPEEDS_HZ, TUBING_PRESSURES_PSI)
    performance = solve(well, OperatingPoint(speeds, pressures))
    return OperatingGrid(performance, limit_margins(well, performance))


def find_best_point(
    grid: OperatingGrid, objective: Objective, economics: Economics
) -> OperatingPoint | None:
    """Best setting within all limits, or None if there is no such setting.

    An exhaustive search is used because the grid is small, the result is easy
    to explain, and it cannot get stuck on a local optimum.

    Many settings produce nearly the same oil, because speed and tubing
    pressure can offset each other. When maximizing oil, the one of those that
    uses the least motor power is chosen. Net value already includes the cost
    of power, so there the highest value simply wins.
    """
    within_limits = np.all([margin >= 0 for margin in grid.margins.values()], axis=0)
    if not within_limits.any():
        return None

    values = objective_value(grid.performance, objective, economics)
    best_value = values[within_limits].max()
    tolerance = TIE_TOLERANCE if objective is Objective.OIL else 0.0
    nearly_best = within_limits & (values >= best_value - tolerance * abs(best_value))

    power = np.where(nearly_best, grid.performance.motor_power_hp, np.inf)
    row, column = np.unravel_index(np.argmin(power), power.shape)
    return OperatingPoint(
        speed_hz=float(SPEEDS_HZ[column]),
        tubing_pressure_psi=float(TUBING_PRESSURES_PSI[row]),
    )


def limit_margins(well: Well, performance: WellPerformance) -> dict[str, Numeric]:
    """Distance to each limit as a fraction of it. Negative means exceeded."""
    return {
        "Minimum intake pressure": (
            performance.intake_pressure_psi / well.min_intake_pressure_psi - 1
        ),
        "Gas entering pump": (
            1 - performance.intake_gas_fraction / well.max_intake_gas_fraction
        ),
        "Gas breakout in tubing": (
            1 - performance.tubing_gas_fraction / well.max_tubing_gas_fraction
        ),
        "Motor load": 1 - performance.motor_load,
        "Pump minimum flow": performance.pump_flow_ratio / MIN_PUMP_FLOW_RATIO - 1,
        "Pump maximum flow": 1 - performance.pump_flow_ratio / MAX_PUMP_FLOW_RATIO,
    }


def exceeded_limits(well: Well, performance: WellPerformance) -> list[str]:
    """Names of the limits broken at a single operating point."""
    margins = limit_margins(well, performance)
    return [name for name, margin in margins.items() if margin < 0]


def objective_value(
    performance: WellPerformance, objective: Objective, economics: Economics
) -> Numeric:
    """The number the optimizer maximizes."""
    if objective is Objective.NET_VALUE:
        return net_daily_value(performance, economics)
    return performance.oil_rate_bpd


def net_daily_value(performance: WellPerformance, economics: Economics) -> Numeric:
    """Oil revenue minus water disposal and electricity, in dollars per day."""
    power_kwh = performance.motor_power_hp * KW_PER_HP * HOURS_PER_DAY
    return (
        performance.oil_rate_bpd * economics.oil_price_per_bbl
        - performance.water_rate_bpd * economics.water_disposal_per_bbl
        - power_kwh * economics.power_price_per_kwh
    )


def value_gain(assessment: Assessment, economics: Economics) -> float:
    """Change in net daily value from following the recommendation, in dollars."""
    if assessment.recommended_performance is None:
        return 0.0
    return float(
        net_daily_value(assessment.recommended_performance, economics)
        - net_daily_value(assessment.current_performance, economics)
    )


def _is_worthwhile(current_value: Numeric, recommended_value: Numeric) -> bool:
    """True when the gain is large enough to justify a field change."""
    gain = recommended_value - current_value
    return bool(gain > MIN_WORTHWHILE_GAIN * abs(current_value))
