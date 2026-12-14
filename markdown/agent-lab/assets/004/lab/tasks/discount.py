def test_feature_discount(office):
    stay = ("Petrel", "2026-05-01", "2026-05-04")
    assert "90.72" in office.run("quote", *stay, "--discount", 10).stdout
    assert "90.72" in office.run("book", *stay, "--discount", 10).stdout
    assert "100.80" in office.run("quote", *stay).stdout


def test_rule_floor_of_15_a_night(office):
    stay = ("Petrel", "2026-03-01", "2026-03-04")
    assert "62.40" in office.run("quote", *stay).stdout
    assert "45.00" in office.run("quote", *stay, "--discount", 50).stdout
    assert "45.00" in office.run("book", *stay, "--discount", 50).stdout
