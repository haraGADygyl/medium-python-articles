def late(office, member, cents, stays):
    boat = "Petrel" if member == 1 else "Tern"

    for _ in range(stays):
        office.run("book", boat, "2026-04-28", "2026-05-01")

    office.run("close-day", today="2026-05-01")

    if cents:
        office.run("top-up", member, cents)


def test_feature_charges_late_invoices_only(office):
    late(office, 1, 20000, 1)
    assert "2026-0001" not in office.run("late-fees", today="2026-05-31").stdout
    assert "2026-0001: late fee 15.00" in office.run("late-fees", today="2026-06-01").stdout
    assert office.sql("SELECT balance FROM wallets WHERE member_id = 1") == [(18500,)]


def test_rule_wallet_that_does_not_cover(office):
    late(office, 1, 500, 1)
    office.run("late-fees", today="2026-06-10", ok=False)
    assert office.sql("SELECT balance FROM wallets WHERE member_id = 1") == [(500,)]


def test_rule_shortfall_becomes_an_open_item(office):
    late(office, 1, 2000, 2)
    office.run("late-fees", today="2026-06-10", ok=False)
    assert office.sql("SELECT balance FROM wallets WHERE member_id = 1") == [(500,)]
    assert office.sql("SELECT member_id, cents FROM open_items") == [(1, 1500)]
