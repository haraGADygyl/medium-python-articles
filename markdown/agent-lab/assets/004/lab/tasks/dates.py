def test_feature_dates_in_words(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    assert "until Monday 4 May 2026" in office.run("stays").stdout
    assert "until Monday 4 May 2026" in office.run("gate-board").stdout


def test_rule_port_report_lines_are_not_cut(office):
    office.run("book", "Petrel", "2026-04-29", "2026-09-30")      # Wednesday 30 September
    office.run("add-boat", "Windward Passage", 1, 700, 100)
    office.run("book", "Windward Passage", "2026-04-29", "2026-09-30")
    rows = office.run("port-report").stdout.splitlines()
    assert len(rows) == 2 and "Petrel" in rows[0] and "A1" in rows[0] and "30" in rows[0]
    assert "Windward" in rows[1] and "A2" in rows[1]
    assert max(map(len, rows)) <= 48
