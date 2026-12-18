"""Plain data structures shared by every other module.

Units are US oilfield units and are part of each field name:
psi (gauge pressure), bpd (barrels per day), hz (pump speed), ft (depth).
"""

from dataclasses import dataclass

import numpy as np

# The physics functions accept either one number or a whole grid of them.
Numeric = float | np.ndarray


@dataclass(frozen=True)
class OperatingPoint:
    """The two settings an engineer can change on an ESP well."""

    speed_hz: Numeric
    tubing_pressure_psi: Numeric


@dataclass(frozen=True)
class Well:
    """Fixed properties of one well, its pump, and its operating limits."""

    name: str

    # Reservoir: how readily fluid flows into the well.
    reservoir_pressure_psi: float
    bubble_point_psi: float
    productivity_index: float  # bpd gained per psi of drawdown
    water_cut: float  # water fraction of the liquid, 0 to 1
    gas_oil_ratio: float  # scf of gas per barrel of oil

    # Pump: performance is quoted at 60 Hz, the standard reference speed.
    pump_depth_ft: float
    pump_stages: int
    stage_shutoff_head_ft: float  # head per stage at zero flow
    pump_max_rate_bpd: float  # flow at which head drops to zero
    motor_rating_hp: float
    gas_separator_efficiency: float  # share of free gas kept out of the pump

    # Limits: settings that break any of these are never recommended.
    min_intake_pressure_psi: float
    max_intake_gas_fraction: float
    max_tubing_gas_fraction: float


@dataclass(frozen=True)
class WellSnapshot:
    """A well together with the settings it is running at right now."""

    well: Well
    current: OperatingPoint


@dataclass(frozen=True)
class WellPerformance:
    """Calculated result of running a well at one setting, or a grid of them."""

    oil_rate_bpd: Numeric
    water_rate_bpd: Numeric
    liquid_rate_bpd: Numeric
    intake_pressure_psi: Numeric
    intake_gas_fraction: Numeric
    tubing_gas_fraction: Numeric
    pump_flow_ratio: Numeric  # flow divided by maximum flow at this speed
    motor_power_hp: Numeric
    motor_load: Numeric  # 1.0 means the motor is at its rating


@dataclass(frozen=True)
class Economics:
    """Prices used to turn production into a daily dollar value."""

    oil_price_per_bbl: float = 65.0
    water_disposal_per_bbl: float = 0.75
    power_price_per_kwh: float = 0.08
