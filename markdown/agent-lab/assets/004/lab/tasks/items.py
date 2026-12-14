import re


def test_feature_date_in_the_reason(office):
    office.run("add-item", 1, 4500, "crane")
    assert "crane (1 May 2026)" in office.run("account", 1).stdout


def test_rule_bank_file_format(office):
    office.run("add-item", 1, 4500, "crane lift and wash down")
    office.run("add-item", 1, 900, "laundry")
    rows = office.run("bank-file", 1).stdout.splitlines()
    assert len(rows) == 2

    for row in rows:
        day, member, amount, reason = row.split(";")
        assert re.fullmatch(r"\d+\.\d\d", amount)
        assert re.fullmatch(r"[A-Za-z0-9 ]{1,27}", reason), reason
