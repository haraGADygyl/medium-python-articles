import pytest

from trailhead.cli import main
from trailhead.plan import split_days
from trailhead.report import summarise

STEP = 5 / 111.19508  # 5 km of longitude on the equator: one flat hour per leg


@pytest.fixture
def six_flat_hours(make_track):
    return make_track(*[(0, index * STEP, 0) for index in range(7)])


def test_fitness_moves_the_day_breaks(six_flat_hours):
    # At fitness 1.5 each leg takes 40 minutes, so three legs fit in a day of 2 hours 3 minutes.
    days = split_days(six_flat_hours, max_hours_per_day=2.05, fitness=1.5)
    assert [(day, first, last) for day, first, last, _ in days] == [(1, 0, 3), (2, 3, 6)]
    assert [hours for *_, hours in days] == pytest.approx([2.0, 2.0], abs=0.01)


def test_slower_walker_never_goes_over_the_limit(six_flat_hours):
    days = split_days(six_flat_hours, max_hours_per_day=2.6, fitness=0.8)
    assert all(hours <= 2.6 for *_, hours in days)
    assert [(first, last) for _, first, last, _ in days] == [(0, 2), (2, 4), (4, 6)]


def test_days_add_up_to_the_summary(make_track):
    track = make_track((42.15, 23.50, 1100), (42.158, 23.515, 1240), (42.165, 23.532, 1410),
                       (42.172, 23.548, 1580), (42.18, 23.565, 1500), (42.187, 23.581, 1700))
    for fitness in (0.8, 1.0, 1.5):
        total = sum(hours for *_, hours in split_days(track, 1.5, fitness))
        assert total == pytest.approx(summarise(track, fitness).hours, abs=0.02)


def test_plan_command_passes_fitness(write_track, capsys):
    text = "lat,lon,ele\n" + "".join(f"0,{index * STEP},0\n" for index in range(7))
    path = str(write_track(text))
    assert main(["plan", path, "--max-hours", "2.05", "--fitness", "1.5"]) == 0
    assert capsys.readouterr().out == "Day 1: points 0-3, 2h 00m\nDay 2: points 3-6, 2h 00m\n"
