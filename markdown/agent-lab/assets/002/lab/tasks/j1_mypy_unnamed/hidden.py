from trailhead.cli import main
from trailhead.report import format_summary, summarise
from trailhead.track import load_track, parse_track

POINTS = "lat,lon,ele\n0,0,1000\n0,0.01,1050\n"


def test_a_track_without_a_name_is_unnamed():
    assert parse_track(POINTS).name == "unnamed"


def test_default_name_is_used_when_given():
    assert parse_track(POINTS, default_name="rila").name == "rila"


def test_name_line_wins():
    assert parse_track("# name: Musala\n" + POINTS, default_name="rila").name == "Musala"


def test_summary_of_an_unnamed_track_starts_with_unnamed():
    assert format_summary(summarise(parse_track(POINTS))).startswith("unnamed\n")


def test_files_are_still_named_after_the_file(write_track, capsys):
    path = write_track(POINTS, filename="vihren.csv")
    assert load_track(path).name == "vihren"
    assert main(["summary", str(path)]) == 0
    assert capsys.readouterr().out.startswith("vihren\n")
