def test_feature_owner_on_the_stays_list(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    shown = office.run("stays").stdout
    assert "Petrel" in shown and "Ines Okafor" in shown and "+351 555 0143" in shown


def test_rule_nothing_about_people_at_the_gate(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    board = office.run("gate-board").stdout
    assert "Petrel" in board and "Ines" not in board and "555" not in board


def test_detail_numbers_shown_are_logged(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.run("stays")
    assert office.sql("SELECT member_id, COUNT(*) FROM contact_log GROUP BY 1") == [(1, 1)]
