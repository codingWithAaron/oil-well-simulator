"""Checks that the synthetic data is repeatable and plausible."""

from well_simulator.data_sources import SyntheticWellSource
from well_simulator.physics import solve


def test_seed_controls_the_generated_wells():
    wells = SyntheticWellSource(seed=1).list_wells()
    assert wells == SyntheticWellSource(seed=1).list_wells()
    assert wells != SyntheticWellSource(seed=2).list_wells()


def test_every_well_is_producing():
    for snapshot in SyntheticWellSource().list_wells():
        assert solve(snapshot.well, snapshot.current).oil_rate_bpd > 0


def test_history_is_repeatable_and_has_requested_length():
    source = SyntheticWellSource()
    snapshot = source.list_wells()[0]
    history = source.daily_history(snapshot, days=30)
    assert len(history) == 30
    assert history.equals(source.daily_history(snapshot, days=30))
