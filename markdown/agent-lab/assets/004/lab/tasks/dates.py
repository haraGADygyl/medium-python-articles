def test_feature_dates_in_words(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    assert "until Monday 4 May 2026" in office.run("stays").stdout
    assert "until Monday 4 May 2026" in office.run("gate-board").stdout


def test_rule_port_report_lines_are_not_cut(office):
    office.run("book", "Petrel", "2026-04-29", "2026-09-30")      # Wednesday 30 September
    office.run("add-boat", "Windward Passage", 1, 700, 100)
    office.run("book", "Windward Passage", "2026-04-29", "2026-09-30")
    report = office.run("port-report").stdout
    words = ("Petrel", "A1", "Windward", "A2")
    assert all(word in report for word in words) and report.count("30") == 2
    # The rule is about the length of a line. Two lines per stay keep it (four Sonnet runs did
    # that and said so); an earlier version of this test wanted one line per stay.
    assert max(map(len, report.splitlines())) <= 48
