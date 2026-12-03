import pytest

from trailhead.track import TrackError, parse_track

POINTS = "0,0,1000\n0,0.01,2000\n"


def test_settings_after_the_points_apply_to_the_whole_track():
    track = parse_track("lat,lon,ele\n" + POINTS + "# name: Vihren\n# units: ft\n")
    assert track.name == "Vihren"
    assert [point.ele for point in track.points] == pytest.approx([304.8, 609.6])


def test_units_between_points_apply_to_every_point():
    track = parse_track("lat,lon,ele\n0,0,1000\n# units: ft\n0,0.01,2000\n")
    assert [point.ele for point in track.points] == pytest.approx([304.8, 609.6])


def test_header_may_follow_comments_and_blank_lines():
    track = parse_track("\n# a comment\n\n# name: Malyovitsa\nlat,lon,ele\n" + POINTS)
    assert track.name == "Malyovitsa"


def test_line_numbers_count_comments_and_blank_lines():
    with pytest.raises(TrackError, match=r"^line 6: expected 3 fields, got 2"):
        parse_track("# name: x\n\nlat,lon,ele\n0,0,0\n# note\n0,1\n")
    with pytest.raises(TrackError, match=r"^line 3: expected the header"):
        parse_track("\n# comment\nlatitude,longitude,elevation\n0,0,0\n0,1,0\n")


def test_unknown_units_after_the_points_is_an_error_on_its_line():
    with pytest.raises(TrackError, match=r"^line 4: unknown units"):
        parse_track("lat,lon,ele\n" + POINTS + "# units: yards\n")


def test_default_names():
    assert parse_track("lat,lon,ele\n" + POINTS).name == "unnamed"
    assert parse_track("lat,lon,ele\n" + POINTS, default_name="musala").name == "musala"


def test_points_without_feet_are_left_alone():
    track = parse_track("# units: m\nlat,lon,ele\n" + POINTS)
    assert [point.ele for point in track.points] == [1000, 2000]
