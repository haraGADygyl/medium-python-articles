import pytest

from trailhead.report import summarise
from trailhead.track import FEET_TO_METRES, TrackError, parse_track

POINTS = "0,0,500\n0,0.01,900\n0,0.02,860\n"


def test_the_constant_is_metres_per_foot():
    assert FEET_TO_METRES == pytest.approx(0.3048)


@pytest.mark.parametrize(
    "text",
    [
        "# units: ft\nlat,lon,ele\n" + POINTS,
        "lat,lon,ele\n" + POINTS + "# units: ft\n",
        "lat,lon,ele\n0,0,500\n# units: ft\n0,0.01,900\n0,0.02,860\n",
    ],
)
def test_feet_anywhere_in_the_file(text):
    track = parse_track(text)
    assert [point.ele for point in track.points] == pytest.approx([152.4, 274.32, 262.128])
    summary = summarise(track)
    assert (summary.gain_m, summary.loss_m) == (121.9, 12.2)


def test_metres_after_the_header_stay_metres():
    track = parse_track("lat,lon,ele\n" + POINTS + "# units: m\n")
    assert [point.ele for point in track.points] == [500, 900, 860]


def test_unknown_units_after_the_header_is_an_error():
    with pytest.raises(TrackError, match="line 5"):
        parse_track("lat,lon,ele\n" + POINTS + "# units: yards\n")
