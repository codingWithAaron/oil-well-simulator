"""Checks that the model behaves the way a real well should."""

import numpy as np
import pytest

from well_simulator.data_sources import SyntheticWellSource
from well_simulator.models import OperatingPoint
from well_simulator.physics import inflow_rate, pump_head, solve, surplus_pressure

SNAPSHOTS = SyntheticWellSource().list_wells()
WELL = SNAPSHOTS[0].well

# Runs a test once for every well in the synthetic field.
for_every_well = pytest.mark.parametrize(
    "snapshot", SNAPSHOTS, ids=lambda snapshot: snapshot.well.name
)


def test_inflow_is_zero_at_reservoir_pressure():
    assert inflow_rate(WELL, WELL.reservoir_pressure_psi) == pytest.approx(0)


def test_inflow_is_continuous_at_bubble_point():
    below = inflow_rate(WELL, WELL.bubble_point_psi - 0.001)
    above = inflow_rate(WELL, WELL.bubble_point_psi + 0.001)
    assert below == pytest.approx(above, abs=0.01)


def test_inflow_matches_vogel_maximum():
    # Published result: maximum rate = rate at bubble point + J * Pb / 1.8.
    rate_at_bubble_point = WELL.productivity_index * (
        WELL.reservoir_pressure_psi - WELL.bubble_point_psi
    )
    expected = (
        rate_at_bubble_point + WELL.productivity_index * WELL.bubble_point_psi / 1.8
    )
    assert inflow_rate(WELL, 0.0) == pytest.approx(expected)


def test_pump_head_follows_affinity_laws():
    # Doubling speed and flow together should give four times the head.
    slow = pump_head(WELL, 300.0, 30.0, gas_fraction=0.0)
    fast = pump_head(WELL, 600.0, 60.0, gas_fraction=0.0)
    assert fast == pytest.approx(4 * slow)


def test_free_gas_reduces_pump_head():
    with_gas = pump_head(WELL, 500.0, 55.0, gas_fraction=0.3)
    without_gas = pump_head(WELL, 500.0, 55.0, gas_fraction=0.0)
    assert with_gas < without_gas


@for_every_well
def test_surplus_pressure_rises_with_intake_pressure(snapshot):
    # The solver relies on this being true, so check it for every well.
    pressures = np.linspace(0, snapshot.well.reservoir_pressure_psi, 500)
    surplus = surplus_pressure(
        snapshot.well,
        pressures,
        snapshot.current.speed_hz,
        snapshot.current.tubing_pressure_psi,
    )
    assert np.all(np.diff(surplus) > 0)


@for_every_well
def test_solution_balances_pump_and_reservoir(snapshot):
    result = solve(snapshot.well, snapshot.current)
    surplus = surplus_pressure(
        snapshot.well,
        result.intake_pressure_psi,
        snapshot.current.speed_hz,
        snapshot.current.tubing_pressure_psi,
    )
    assert surplus == pytest.approx(0, abs=0.01)


def test_higher_speed_gives_more_oil_and_lower_intake_pressure():
    result = solve(WELL, OperatingPoint(np.array([50.0, 55.0, 60.0]), 200.0))
    assert np.all(np.diff(result.oil_rate_bpd) > 0)
    assert np.all(np.diff(result.intake_pressure_psi) < 0)


def test_higher_tubing_pressure_gives_less_oil_and_less_gas_breakout():
    result = solve(WELL, OperatingPoint(55.0, np.array([100.0, 200.0, 300.0])))
    assert np.all(np.diff(result.oil_rate_bpd) < 0)
    assert np.all(np.diff(result.tubing_gas_fraction) < 0)


def test_pump_that_is_too_slow_produces_nothing():
    result = solve(WELL, OperatingPoint(10.0, 200.0))
    assert result.liquid_rate_bpd == pytest.approx(0, abs=0.01)
