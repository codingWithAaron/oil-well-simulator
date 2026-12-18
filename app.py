"""Streamlit interface. Run with: streamlit run app.py

This file only handles layout and user input. Calculations are in the
well_simulator package.
"""

from datetime import datetime

import pandas as pd
import streamlit as st

from well_simulator.data_sources import SyntheticWellSource, WellDataSource
from well_simulator.models import Economics, OperatingPoint, WellSnapshot
from well_simulator.operating_map import operating_map
from well_simulator.optimizer import (
    Assessment,
    Objective,
    Status,
    assess_well,
    exceeded_limits,
    net_daily_value,
    value_gain,
)
from well_simulator.physics import solve

HISTORY_DAYS = 60

# To use real data, replace this with another WellDataSource.
DATA_SOURCE: WellDataSource = SyntheticWellSource()


# --- Data loading: cached so that reruns do not repeat the calculations ------


@st.cache_data
def load_assessments(objective: Objective, economics: Economics) -> list[Assessment]:
    """Assess every well, most urgent first."""
    assessments = [
        assess_well(snapshot, objective, economics)
        for snapshot in DATA_SOURCE.list_wells()
    ]
    urgency = list(Status)  # The enum lists statuses from most to least urgent.

    def sort_key(item: Assessment) -> tuple[int, float]:
        # Within a status, the largest gain in the chosen goal comes first.
        if objective is Objective.NET_VALUE:
            gain = value_gain(item, economics)
        else:
            gain = item.oil_gain_bpd
        return urgency.index(item.status), -gain

    return sorted(assessments, key=sort_key)


@st.cache_data
def load_history(snapshot: WellSnapshot) -> pd.DataFrame:
    return DATA_SOURCE.daily_history(snapshot, HISTORY_DAYS)


# --- Page sections -----------------------------------------------------------


def render_sidebar() -> tuple[Objective, Economics]:
    """Show the optimization settings and return what the user chose."""
    st.sidebar.header("Optimization")
    objective = st.sidebar.radio("Maximize", list(Objective))

    st.sidebar.subheader("Prices")
    st.sidebar.caption(
        "Prices always update the dollar figures. They change the recommended "
        "settings only when maximizing net daily value."
    )
    defaults = Economics()
    economics = Economics(
        oil_price_per_bbl=st.sidebar.number_input(
            "Oil price ($ per bbl)", 0.0, value=defaults.oil_price_per_bbl, step=1.0
        ),
        water_disposal_per_bbl=st.sidebar.number_input(
            "Water disposal ($ per bbl)",
            0.0,
            value=defaults.water_disposal_per_bbl,
            step=0.05,
        ),
        power_price_per_kwh=st.sidebar.number_input(
            "Power price ($ per kWh)",
            0.0,
            value=defaults.power_price_per_kwh,
            step=0.01,
        ),
    )
    return objective, economics


def render_field_overview(assessments: list[Assessment], economics: Economics) -> None:
    """Show field totals and a list of wells to act on."""
    need_attention = [a for a in assessments if a.status is not Status.ON_TARGET]
    total_oil = sum(a.current_performance.oil_rate_bpd for a in assessments)
    total_gain = sum(a.oil_gain_bpd for a in need_attention)
    total_value_gain = sum(value_gain(a, economics) for a in need_attention)

    columns = st.columns(4)
    columns[0].metric("Field oil rate", f"{total_oil:,.0f} bpd")
    columns[1].metric(
        "Wells needing attention", f"{len(need_attention)} of {len(assessments)}"
    )
    columns[2].metric("Oil change if adjusted", f"{total_gain:+,.0f} bpd")
    columns[3].metric("Value change per day", format_dollars(total_value_gain))

    show_all = st.toggle("Show wells that are on target")
    visible = assessments if show_all else need_attention
    st.dataframe(
        pd.DataFrame(
            {
                "Well": a.snapshot.well.name,
                "Status": a.status.value,
                "Limits exceeded": ", ".join(a.exceeded_limits) or "None",
                "Oil rate (bpd)": round(float(a.current_performance.oil_rate_bpd)),
                "New speed (Hz)": a.recommended.speed_hz if a.recommended else None,
                "Oil change (bpd)": round(a.oil_gain_bpd),
                "Value change ($ per day)": round(value_gain(a, economics)),
            }
            for a in visible
        ),
        hide_index=True,
        # Show every row, so wells added by the toggle are not hidden by scrolling.
        height="content",
    )


def render_well(assessment: Assessment, economics: Economics) -> None:
    """Show the map, comparison, decision buttons, and trends for one well."""
    snapshot = assessment.snapshot
    well_name = snapshot.well.name

    st.write(describe_recommendation(assessment))
    candidate = operating_map(assessment, key=f"map-{well_name}")

    st.subheader("Compare settings")
    settings = {"Current": snapshot.current}
    if assessment.recommended:
        settings["Recommended"] = assessment.recommended
    settings["Your setting"] = candidate
    st.table(compare_settings(snapshot, settings, economics))

    render_decision_buttons(assessment, candidate)

    st.subheader(f"Last {HISTORY_DAYS} days")
    history = load_history(snapshot)
    left, right = st.columns(2)
    left.caption("Oil rate (bpd)")
    left.line_chart(history["oil_rate_bpd"], x_label="", y_label="")
    right.caption("Intake pressure (psi)")
    right.line_chart(history["intake_pressure_psi"], x_label="", y_label="")


def render_decision_buttons(assessment: Assessment, candidate: OperatingPoint) -> None:
    """Let the engineer accept or reject. Nothing is sent to a real pump."""
    well = assessment.snapshot.well
    recommended = assessment.recommended
    candidate_is_unsafe = bool(exceeded_limits(well, solve(well, candidate)))

    columns = st.columns(3)
    if columns[0].button(
        "Approve recommended", disabled=recommended is None, width="stretch"
    ):
        log_decision(well.name, "Approved recommended", recommended)
    if columns[1].button(
        "Approve your setting",
        disabled=candidate_is_unsafe,
        help="Unavailable while your setting exceeds a limit.",
        width="stretch",
    ):
        log_decision(well.name, "Approved own setting", candidate)
    if columns[2].button(
        "Reject recommended", disabled=recommended is None, width="stretch"
    ):
        log_decision(well.name, "Rejected recommended", recommended)


def render_decision_log() -> None:
    """Show decisions made since the page was opened."""
    st.header("Decision log")
    decisions = st.session_state.get("decisions", [])
    if decisions:
        st.dataframe(pd.DataFrame(decisions), hide_index=True)
    else:
        st.write("No decisions yet. The log is cleared when the page is reloaded.")


# --- Helpers -----------------------------------------------------------------


def format_dollars(amount: float) -> str:
    """Show the sign before the dollar symbol, such as +$1,200 or -$300."""
    sign = "-" if amount < 0 else "+"
    return f"{sign}${abs(amount):,.0f}"


def describe_recommendation(assessment: Assessment) -> str:
    """Explain the recommendation in one or two sentences."""
    recommended = assessment.recommended
    if recommended is None:
        return "No setting on the map satisfies every limit. Review this well manually."
    if assessment.status is Status.ON_TARGET:
        return "This well is already close to its best setting. No change is needed."

    current = assessment.snapshot.current
    change = (
        f"Change speed from {current.speed_hz:.1f} to {recommended.speed_hz:.1f} Hz "
        f"and tubing pressure from {current.tubing_pressure_psi:.0f} to "
        f"{recommended.tubing_pressure_psi:.0f} psi. "
        f"Expected oil change: {assessment.oil_gain_bpd:+.0f} bpd."
    )
    if assessment.exceeded_limits:
        limits = ", ".join(assessment.exceeded_limits).lower()
        return f"{change} This brings the well back within limits ({limits})."
    return change


def compare_settings(
    snapshot: WellSnapshot, settings: dict[str, OperatingPoint], economics: Economics
) -> pd.DataFrame:
    """Build a table with one column per setting, calculated exactly."""
    columns = {}
    for label, point in settings.items():
        result = solve(snapshot.well, point)
        exceeded = exceeded_limits(snapshot.well, result)
        columns[label] = {
            "Pump speed (Hz)": f"{point.speed_hz:.1f}",
            "Tubing pressure (psi)": f"{point.tubing_pressure_psi:.0f}",
            "Oil rate (bpd)": f"{result.oil_rate_bpd:,.0f}",
            "Intake pressure (psi)": f"{result.intake_pressure_psi:,.0f}",
            "Gas entering pump": f"{result.intake_gas_fraction:.0%}",
            "Gas at top of tubing": f"{result.tubing_gas_fraction:.0%}",
            "Motor load": f"{result.motor_load:.0%}",
            "Net value ($ per day)": f"{net_daily_value(result, economics):,.0f}",
            "Limits exceeded": ", ".join(exceeded) or "None",
        }
    return pd.DataFrame(columns)


def log_decision(well_name: str, decision: str, point: OperatingPoint) -> None:
    """Add a decision to the log, newest first."""
    entry = {
        "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Well": well_name,
        "Decision": decision,
        "Pump speed (Hz)": point.speed_hz,
        "Tubing pressure (psi)": point.tubing_pressure_psi,
    }
    st.session_state.setdefault("decisions", []).insert(0, entry)
    st.toast(f"{well_name}: {decision.lower()}")


def main() -> None:
    st.set_page_config(page_title="Well Simulator", layout="wide")
    st.title("Well Simulator")
    st.caption(
        "Finds better pump settings for wells lifted by electrical submersible "
        "pumps. All wells and readings are synthetic."
    )

    objective, economics = render_sidebar()
    assessments = load_assessments(objective, economics)
    render_field_overview(assessments, economics)

    st.header("Review a well")
    by_name = {a.snapshot.well.name: a for a in assessments}
    selected = st.selectbox("Well", list(by_name))
    render_well(by_name[selected], economics)

    render_decision_log()


main()
