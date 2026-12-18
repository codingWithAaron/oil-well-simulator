"""Where well data comes from.

The app depends only on the WellDataSource interface. To use a real API, write
another class with the same two methods and create it in app.py instead.
"""

from dataclasses import replace
from datetime import date
from typing import Protocol

import numpy as np
import pandas as pd

from .models import OperatingPoint, Well, WellSnapshot
from .physics import (
    PUMP_BEST_FLOW_RATIO,
    REFERENCE_SPEED_HZ,
    inflow_rate,
    intake_gas_fraction,
    liquid_gradient,
    pump_head,
    required_discharge_pressure,
    solve,
)


class WellDataSource(Protocol):
    """The data the app needs, regardless of where it is stored."""

    def list_wells(self) -> list[WellSnapshot]:
        """Return every well with its current settings."""
        ...

    def daily_history(self, snapshot: WellSnapshot, days: int) -> pd.DataFrame:
        """Return daily readings indexed by date, oldest first.

        Columns: oil_rate_bpd, intake_pressure_psi.
        """
        ...


class SyntheticWellSource:
    """Generates a made-up field. The same seed always gives the same wells."""

    # Assumed loss of reservoir pressure per day, used to create a trend.
    DAILY_PRESSURE_DECLINE = 0.0008
    # Random gauge and flow meter error, as a fraction of the reading.
    MEASUREMENT_NOISE = 0.015

    def __init__(self, well_count: int = 20, seed: int = 7) -> None:
        self._well_count = well_count
        self._seed = seed

    def list_wells(self) -> list[WellSnapshot]:
        rng = np.random.default_rng(self._seed)
        return [
            _create_snapshot(rng, number) for number in range(1, self._well_count + 1)
        ]

    def daily_history(self, snapshot: WellSnapshot, days: int) -> pd.DataFrame:
        # Seeding from the well name keeps each well's history stable.
        rng = np.random.default_rng([self._seed, *snapshot.well.name.encode()])
        dates = pd.date_range(end=date.today(), periods=days, freq="D", name="date")

        rows = []
        for days_ago in range(days - 1, -1, -1):
            # Reservoir pressure was higher in the past, then declined to today.
            past_pressure = snapshot.well.reservoir_pressure_psi * (
                1 + self.DAILY_PRESSURE_DECLINE * days_ago
            )
            past_well = replace(snapshot.well, reservoir_pressure_psi=past_pressure)
            performance = solve(past_well, snapshot.current)
            rows.append(
                {
                    "oil_rate_bpd": float(performance.oil_rate_bpd),
                    "intake_pressure_psi": float(performance.intake_pressure_psi),
                }
            )

        history = pd.DataFrame(rows, index=dates)
        return history * rng.normal(1, self.MEASUREMENT_NOISE, history.shape)


def _create_snapshot(rng: np.random.Generator, number: int) -> WellSnapshot:
    """Create one random well and the settings it is currently running at."""
    well_without_pump = Well(
        name=f"Well {number:02d}",
        reservoir_pressure_psi=rng.uniform(2800, 3600),
        bubble_point_psi=rng.uniform(1800, 2500),
        productivity_index=rng.uniform(0.6, 1.5),
        water_cut=rng.uniform(0.55, 0.85),
        gas_oil_ratio=rng.uniform(500, 1200),
        pump_depth_ft=rng.uniform(8000, 10000),
        stage_shutoff_head_ft=rng.uniform(40, 50),
        gas_separator_efficiency=rng.uniform(0.65, 0.85),
        min_intake_pressure_psi=rng.uniform(300, 450),
        max_intake_gas_fraction=0.35,
        max_tubing_gas_fraction=0.60,
        # Placeholders, replaced when the pump is sized.
        pump_stages=1,
        pump_max_rate_bpd=1.0,
        motor_rating_hp=1.0,
    )
    current = OperatingPoint(
        speed_hz=round(rng.uniform(46, 60) * 2) / 2,  # nearest 0.5 Hz
        tubing_pressure_psi=float(round(rng.uniform(120, 380), -1)),  # nearest 10
    )
    return WellSnapshot(_size_pump(well_without_pump, rng), current)


def _size_pump(well: Well, rng: np.random.Generator) -> Well:
    """Choose a pump that meets a design target near its best efficiency."""
    design_point = OperatingPoint(speed_hz=55.0, tubing_pressure_psi=200.0)
    design_intake_pressure = rng.uniform(450, 750)
    speed_ratio = design_point.speed_hz / REFERENCE_SPEED_HZ

    # 1. Pick a pump size whose best efficiency matches the design flow rate.
    rate = float(inflow_rate(well, design_intake_pressure))
    well = replace(well, pump_max_rate_bpd=rate / speed_ratio / PUMP_BEST_FLOW_RATIO)

    # 2. Add enough stages to lift that rate. The well still has one stage
    #    here, so its pump head is the head of a single stage.
    gas_fraction = intake_gas_fraction(well, design_intake_pressure)
    head_per_stage = pump_head(well, rate, design_point.speed_hz, gas_fraction)
    pressure_to_add = (
        required_discharge_pressure(well, rate, design_point.tubing_pressure_psi)
        - design_intake_pressure
    )
    head_needed = pressure_to_add / liquid_gradient(well)
    well = replace(well, pump_stages=int(np.ceil(head_needed / head_per_stage)))

    # 3. Choose a motor with some spare capacity above its design power.
    design_power = float(solve(well, design_point).motor_power_hp)
    spare_capacity = rng.uniform(1.1, 1.4)
    return replace(well, motor_rating_hp=design_power / speed_ratio * spare_capacity)
