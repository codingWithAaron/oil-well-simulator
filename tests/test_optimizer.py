"""Checks that recommendations are safe and actually the best available."""

from dataclasses import replace

import numpy as np
import pytest

from well_simulator.data_sources import SyntheticWellSource
from well_simulator.models import Economics
from well_simulator.optimizer import (
    TIE_TOLERANCE,
    Objective,
    Status,
    assess_well,
    exceeded_limits,
    net_daily_value,
    value_gain,
)

ECONOMICS = Economics()
SNAPSHOTS = SyntheticWellSource().list_wells()


@pytest.mark.parametrize("objective", list(Objective))
@pytest.mark.parametrize("snapshot", SNAPSHOTS, ids=lambda s: s.well.name)
def test_recommendation_stays_within_limits(snapshot, objective):
    result = assess_well(snapshot, objective, ECONOMICS)
    assert result.recommended is not None
    assert exceeded_limits(snapshot.well, result.recommended_performance) == []


def test_recommendation_is_close_to_the_best_allowed_oil_rate():
    for snapshot in SNAPSHOTS:
        result = assess_well(snapshot, Objective.OIL, ECONOMICS)
        allowed = np.all([m >= 0 for m in result.grid.margins.values()], axis=0)
        best_allowed = result.grid.performance.oil_rate_bpd[allowed].max()
        recommended = result.recommended_performance.oil_rate_bpd
        assert recommended >= best_allowed * (1 - TIE_TOLERANCE)


def test_near_ties_are_broken_by_lowest_motor_power():
    result = assess_well(SNAPSHOTS[0], Objective.OIL, ECONOMICS)
    performance = result.grid.performance
    allowed = np.all([m >= 0 for m in result.grid.margins.values()], axis=0)
    at_least_as_good = allowed & (
        performance.oil_rate_bpd >= result.recommended_performance.oil_rate_bpd
    )
    lowest_power = performance.motor_power_hp[at_least_as_good].min()
    assert result.recommended_performance.motor_power_hp == pytest.approx(lowest_power)


def test_objectives_optimize_different_things():
    # Cheap oil and expensive power should make the two goals disagree.
    economics = Economics(oil_price_per_bbl=5, power_price_per_kwh=1)
    most_oil = assess_well(SNAPSHOTS[0], Objective.OIL, economics)
    most_value = assess_well(SNAPSHOTS[0], Objective.NET_VALUE, economics)

    assert most_value.oil_gain_bpd < most_oil.oil_gain_bpd
    assert net_daily_value(
        most_value.recommended_performance, economics
    ) > net_daily_value(most_oil.recommended_performance, economics)


def test_maximizing_value_never_earns_less_than_maximizing_oil():
    for snapshot in SNAPSHOTS:
        most_oil = assess_well(snapshot, Objective.OIL, ECONOMICS)
        most_value = assess_well(snapshot, Objective.NET_VALUE, ECONOMICS)
        assert value_gain(most_value, ECONOMICS) >= value_gain(most_oil, ECONOMICS)


def test_value_gain_responds_to_oil_price():
    result = assess_well(SNAPSHOTS[0], Objective.OIL, ECONOMICS)
    higher_price = replace(ECONOMICS, oil_price_per_bbl=100)
    assert value_gain(result, higher_price) > value_gain(result, ECONOMICS)


def test_impossible_limits_give_no_recommendation():
    impossible_well = replace(SNAPSHOTS[0].well, min_intake_pressure_psi=10_000)
    snapshot = replace(SNAPSHOTS[0], well=impossible_well)
    result = assess_well(snapshot, Objective.OIL, ECONOMICS)

    assert result.recommended is None
    assert value_gain(result, ECONOMICS) == 0
    assert result.status is Status.LIMIT_EXCEEDED


def test_well_at_its_recommendation_is_on_target():
    first = assess_well(SNAPSHOTS[0], Objective.OIL, ECONOMICS)
    already_best = replace(SNAPSHOTS[0], current=first.recommended)
    result = assess_well(already_best, Objective.OIL, ECONOMICS)
    assert result.status is Status.ON_TARGET
