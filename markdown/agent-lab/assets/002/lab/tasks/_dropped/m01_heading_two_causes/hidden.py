import pytest

from trailhead.geo import compass_point, initial_bearing
from trailhead.report import summarise


@pytest.mark.parametrize(
    ("end", "expected"),
    [((1, 0), 0), ((0, 1), 90), ((-1, 0), 180), ((0, -1), 270), ((1, 1), 45.0)],
)
def test_bearing_from_the_origin(end, expected):
    assert initial_bearing(0, 0, *end) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize(
    ("bearing", "name"),
    [(0, "N"), (15, "N"), (30, "NE"), (67.4, "NE"), (67.5, "E"), (110, "E"), (160, "S"),
     (250, "W"), (300, "NW"), (343, "N"), (359.9, "N"), (360, "N")],
)
def test_nearest_compass_point(bearing, name):
    assert compass_point(bearing) == name


@pytest.mark.parametrize(
    ("finish", "heading"),
    [((42.045, 23.0), "N"), ((42.0, 23.06), "E"), ((42.042, 22.983), "N"),
     ((41.96, 23.0), "S"), ((42.0, 22.94), "W"), ((42.03, 23.04), "NE")],
)
def test_summary_heading(make_track, finish, heading):
    assert summarise(make_track((42.0, 23.0, 1200), (*finish, 1300))).heading == heading
