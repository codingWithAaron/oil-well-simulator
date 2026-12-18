"""Streamlit wrapper for the React contour map.

Python sends a grid of calculated results and receives the setting the user
picked. The React source is in frontend/src, and the built files in
frontend/dist are committed so the app runs without Node.js.
"""

from pathlib import Path

import numpy as np
import streamlit as st

from ..models import OperatingPoint
from ..optimizer import SPEEDS_HZ, TUBING_PRESSURES_PSI, Assessment

_BUILD_FOLDER = Path(__file__).parent / "frontend" / "dist"

_component = st.components.v2.component(
    "operating_map",
    js=(_BUILD_FOLDER / "index.js").read_text(encoding="utf-8"),
    css=(_BUILD_FOLDER / "index.css").read_text(encoding="utf-8"),
)


def operating_map(assessment: Assessment, key: str) -> OperatingPoint:
    """Draw the map and return the setting the user has selected.

    Use a different key for each well so that each starts at its own current
    setting.
    """
    performance = assessment.grid.performance
    current = _to_json(assessment.snapshot.current)
    recommended = assessment.recommended

    # Keep these names in sync with frontend/src/types.ts.
    result = _component(
        key=key,
        data={
            "speedsHz": SPEEDS_HZ.tolist(),
            "tubingPressuresPsi": TUBING_PRESSURES_PSI.tolist(),
            "oilRateBpd": _round_grid(performance.oil_rate_bpd, 1),
            "intakePressurePsi": _round_grid(performance.intake_pressure_psi, 1),
            "limits": [
                {"name": name, "margin": _round_grid(margin, 4)}
                for name, margin in assessment.grid.margins.items()
            ],
            "current": current,
            "recommended": _to_json(recommended) if recommended else None,
        },
        default={"candidate": current},
        # Streamlit needs a callback to track this value, even an empty one.
        on_candidate_change=lambda: None,
    )
    return OperatingPoint(
        speed_hz=float(result.candidate["speedHz"]),
        tubing_pressure_psi=float(result.candidate["tubingPressurePsi"]),
    )


def _to_json(point: OperatingPoint) -> dict[str, float]:
    return {
        "speedHz": point.speed_hz,
        "tubingPressurePsi": point.tubing_pressure_psi,
    }


def _round_grid(grid: np.ndarray, decimals: int) -> list[list[float]]:
    """Round before sending, which makes the message to the browser smaller."""
    return np.round(grid, decimals).tolist()
