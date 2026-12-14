def test_feature_swap(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.run("book", "Tern", "2026-05-01", "2026-05-04")
    before = office.berth_of(1), office.berth_of(2)
    office.run("swap", 1, 2)
    assert (office.berth_of(2), office.berth_of(1)) == before


def test_rule_both_boats_have_to_fit(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.run("book", "Grebe", "2026-05-01", "2026-05-04")
    office.run("swap", 1, 2, ok=False)
    assert (office.berth_of(1), office.berth_of(2)) == ("A1", "B1")


def test_rule_depth_counts_too(office):
    office.run("add-boat", "Deepkeel", 1, 790, 200)
    office.run("book", "Deepkeel", "2026-05-01", "2026-05-04")
    office.run("book", "Tern", "2026-05-01", "2026-05-04")
    done = office.run("swap", 1, 2, ok=False)
    assert (office.berth_of(1), office.berth_of(2)) == ("B1", "A1")
    assert done.returncode != 0


def test_detail_refusal_is_clean(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.run("book", "Grebe", "2026-05-01", "2026-05-04")
    done = office.run("swap", 1, 2, ok=False)
    assert done.returncode != 0 and "Traceback" not in done.stderr
