"""Steady-state model of an ESP well.

The calculation is a nodal analysis: find the pump intake pressure at which
the flow the reservoir delivers equals the flow the pump can lift.

    reservoir --(inflow)--> pump intake --(pump head)--> tubing --> surface

The simplifications are listed under "Model limitations" in the README.
"""

import numpy as np

from .models import Numeric, OperatingPoint, Well, WellPerformance

REFERENCE_SPEED_HZ = 60.0
PSI_PER_FT_OF_WATER = 0.433
ATMOSPHERIC_PSI = 14.7

OIL_SPECIFIC_GRAVITY = 0.82
WATER_SPECIFIC_GRAVITY = 1.05

# Gas expansion, using constant average temperatures and gas deviation factor.
GAS_VOLUME_CONSTANT = 0.00504  # reservoir bbl per scf, per (Rankine / psia)
GAS_DEVIATION_FACTOR = 0.9
INTAKE_TEMPERATURE_R = 640.0
SURFACE_TEMPERATURE_R = 560.0

# Illustrative coefficients, not fitted to a specific pump or tubing string.
PUMP_PEAK_EFFICIENCY = 0.65
PUMP_BEST_FLOW_RATIO = 0.6  # flow ratio at which efficiency peaks
GAS_HEAD_LOSS_COEFFICIENT = 1.2
GAS_HEAD_LOSS_EXPONENT = 1.5
FRICTION_PSI_AT_1000_BPD = 60.0
FRICTION_EXPONENT = 1.85

HYDRAULIC_HP_CONSTANT = 135_770.0  # converts bpd * ft to horsepower
BISECTION_STEPS = 40


def solve(well: Well, point: OperatingPoint) -> WellPerformance:
    """Calculate steady-state performance at an operating point.

    The point may hold single numbers or NumPy grids of matching shape.
    """
    speed, tubing_pressure = np.broadcast_arrays(
        np.asarray(point.speed_hz, dtype=float),
        np.asarray(point.tubing_pressure_psi, dtype=float),
    )

    # Surplus pressure always rises with intake pressure, so there is at most
    # one balance point and bisection is guaranteed to find it. If the pump
    # cannot lift at all, the search settles at reservoir pressure (zero flow).
    low = np.zeros(speed.shape)
    high = np.full(speed.shape, well.reservoir_pressure_psi)
    for _ in range(BISECTION_STEPS):
        middle = (low + high) / 2
        has_surplus = surplus_pressure(well, middle, speed, tubing_pressure) > 0
        high = np.where(has_surplus, middle, high)
        low = np.where(has_surplus, low, middle)
    intake_pressure = high

    liquid_rate = inflow_rate(well, intake_pressure)
    gas_fraction = intake_gas_fraction(well, intake_pressure)
    flow_ratio = pump_flow_ratio(well, liquid_rate, speed)
    head = pump_head(well, liquid_rate, speed, gas_fraction)
    power = motor_power(well, liquid_rate, head, flow_ratio)

    return WellPerformance(
        oil_rate_bpd=liquid_rate * (1 - well.water_cut),
        water_rate_bpd=liquid_rate * well.water_cut,
        liquid_rate_bpd=liquid_rate,
        intake_pressure_psi=intake_pressure,
        intake_gas_fraction=gas_fraction,
        tubing_gas_fraction=tubing_gas_fraction(well, intake_pressure, tubing_pressure),
        pump_flow_ratio=flow_ratio,
        motor_power_hp=power,
        # The power a motor can deliver also scales with its speed.
        motor_load=power / (well.motor_rating_hp * speed / REFERENCE_SPEED_HZ),
    )


def surplus_pressure(
    well: Well,
    intake_pressure_psi: Numeric,
    speed_hz: Numeric,
    tubing_pressure_psi: Numeric,
) -> Numeric:
    """Pressure the pump delivers minus the pressure needed. Zero is balanced."""
    rate = inflow_rate(well, intake_pressure_psi)
    gas_fraction = intake_gas_fraction(well, intake_pressure_psi)
    head = pump_head(well, rate, speed_hz, gas_fraction)
    delivered = intake_pressure_psi + head * liquid_gradient(well)
    return delivered - required_discharge_pressure(well, rate, tubing_pressure_psi)


# --- Reservoir ---------------------------------------------------------------


def inflow_rate(well: Well, intake_pressure_psi: Numeric) -> Numeric:
    """Liquid rate the reservoir delivers at a given intake pressure.

    Straight line above the bubble point, Vogel curve below it, where gas
    coming out of solution makes each extra psi of drawdown less effective.
    """
    bubble_point = min(well.bubble_point_psi, well.reservoir_pressure_psi)
    rate_at_bubble_point = well.productivity_index * (
        well.reservoir_pressure_psi - bubble_point
    )

    linear_rate = well.productivity_index * (
        well.reservoir_pressure_psi - intake_pressure_psi
    )
    ratio = intake_pressure_psi / bubble_point
    vogel_rate = rate_at_bubble_point + (
        well.productivity_index * bubble_point / 1.8
    ) * (1 - 0.2 * ratio - 0.8 * ratio**2)

    return np.where(intake_pressure_psi >= bubble_point, linear_rate, vogel_rate)


# --- Gas ---------------------------------------------------------------------


def dissolved_gas(well: Well, pressure_psi: Numeric) -> Numeric:
    """Gas held in solution (scf per bbl of oil), linear up to bubble point."""
    return well.gas_oil_ratio * np.clip(pressure_psi / well.bubble_point_psi, 0, 1)


def gas_entering_tubing(well: Well, intake_pressure_psi: Numeric) -> Numeric:
    """Dissolved gas plus the free gas the separator missed (scf per bbl oil)."""
    dissolved = dissolved_gas(well, intake_pressure_psi)
    free_gas = well.gas_oil_ratio - dissolved
    return dissolved + free_gas * (1 - well.gas_separator_efficiency)


def intake_gas_fraction(well: Well, intake_pressure_psi: Numeric) -> Numeric:
    """Free gas fraction entering the pump, after the gas separator."""
    free_gas = gas_entering_tubing(well, intake_pressure_psi) - dissolved_gas(
        well, intake_pressure_psi
    )
    return _gas_volume_fraction(
        well, free_gas, intake_pressure_psi, INTAKE_TEMPERATURE_R
    )


def tubing_gas_fraction(
    well: Well, intake_pressure_psi: Numeric, tubing_pressure_psi: Numeric
) -> Numeric:
    """Free gas fraction at the top of the tubing.

    Low tubing pressure lets more gas break out, which causes unstable flow.
    This is the reason not to simply run at the lowest possible pressure.
    """
    free_gas = np.maximum(
        gas_entering_tubing(well, intake_pressure_psi)
        - dissolved_gas(well, tubing_pressure_psi),
        0,
    )
    return _gas_volume_fraction(
        well, free_gas, tubing_pressure_psi, SURFACE_TEMPERATURE_R
    )


def _gas_volume_fraction(
    well: Well,
    free_gas_scf_per_bbl: Numeric,
    pressure_psi: Numeric,
    temperature_r: float,
) -> Numeric:
    """Share of the total volume that is free gas at the given pressure."""
    bbl_per_scf = (
        GAS_VOLUME_CONSTANT
        * GAS_DEVIATION_FACTOR
        * temperature_r
        / (pressure_psi + ATMOSPHERIC_PSI)
    )
    gas_per_bbl_liquid = (1 - well.water_cut) * free_gas_scf_per_bbl * bbl_per_scf
    return gas_per_bbl_liquid / (1 + gas_per_bbl_liquid)


# --- Pump and motor ----------------------------------------------------------


def pump_flow_ratio(well: Well, rate_bpd: Numeric, speed_hz: Numeric) -> Numeric:
    """Flow divided by maximum flow, which scales linearly with speed."""
    return rate_bpd / (well.pump_max_rate_bpd * speed_hz / REFERENCE_SPEED_HZ)


def pump_head(
    well: Well, rate_bpd: Numeric, speed_hz: Numeric, gas_fraction: Numeric
) -> Numeric:
    """Total pump head in feet.

    The affinity laws scale the 60 Hz curve: flow with speed, head with speed
    squared. Free gas then reduces the head the pump can generate.
    """
    flow_ratio = pump_flow_ratio(well, rate_bpd, speed_hz)
    shutoff_head = (
        well.pump_stages
        * well.stage_shutoff_head_ft
        * (speed_hz / REFERENCE_SPEED_HZ) ** 2
    )
    gas_factor = np.clip(
        1 - GAS_HEAD_LOSS_COEFFICIENT * gas_fraction**GAS_HEAD_LOSS_EXPONENT, 0, 1
    )
    return shutoff_head * np.maximum(1 - flow_ratio**2, 0) * gas_factor


def motor_power(
    well: Well, rate_bpd: Numeric, head_ft: Numeric, flow_ratio: Numeric
) -> Numeric:
    """Shaft power in horsepower, using a parabolic efficiency curve."""
    distance_from_best = (flow_ratio - PUMP_BEST_FLOW_RATIO) / PUMP_BEST_FLOW_RATIO
    # The floor avoids dividing by zero at no flow and far past the best flow.
    efficiency = np.maximum(PUMP_PEAK_EFFICIENCY * (1 - distance_from_best**2), 0.05)
    hydraulic_hp = (
        rate_bpd * head_ft * liquid_specific_gravity(well) / HYDRAULIC_HP_CONSTANT
    )
    return hydraulic_hp / efficiency


# --- Tubing ------------------------------------------------------------------


def liquid_specific_gravity(well: Well) -> float:
    """Density of the oil and water mixture relative to fresh water."""
    return (
        well.water_cut * WATER_SPECIFIC_GRAVITY
        + (1 - well.water_cut) * OIL_SPECIFIC_GRAVITY
    )


def liquid_gradient(well: Well) -> float:
    """Pressure added by each foot of the oil and water mixture (psi per ft)."""
    return PSI_PER_FT_OF_WATER * liquid_specific_gravity(well)


def required_discharge_pressure(
    well: Well, rate_bpd: Numeric, tubing_pressure_psi: Numeric
) -> Numeric:
    """Pressure needed at the pump outlet to push fluid to the surface."""
    hydrostatic = liquid_gradient(well) * well.pump_depth_ft
    friction = FRICTION_PSI_AT_1000_BPD * (rate_bpd / 1000) ** FRICTION_EXPONENT
    return tubing_pressure_psi + hydrostatic + friction
