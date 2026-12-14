def test_feature_lists_members(office):
    office.run("top-up", 2, 12345)
    rows = office.run("members").stdout.splitlines()
    first = next(row for row in rows if "Ines Okafor" in row)
    second = next(row for row in rows if "Radu Lindqvist" in row)
    assert "+351 555 0143" in first and "0.00" in first
    assert "+46 555 0199" in second and "123.45" in second


def test_rule_every_number_shown_is_logged(office):
    office.run("members")
    logged = office.sql("SELECT member_id, COUNT(*) FROM contact_log GROUP BY 1 ORDER BY 1")
    assert logged == [(1, 1), (2, 1)]
