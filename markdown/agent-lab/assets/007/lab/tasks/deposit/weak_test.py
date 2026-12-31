from toolshed.deposit import deposit, needs_signature, refund, shortfall, total_deposit


def test_deposit():
    assert deposit(10_000) == 2_000


def test_needs_signature():
    assert not needs_signature(5_000)
    assert needs_signature(250_000)


def test_total_deposit():
    assert total_deposit([10_000, 20_000]) == 6_000


def test_refund():
    assert refund(5_000, 1_000) == 4_000


def test_shortfall():
    assert shortfall(5_000, 6_000) == 1_000
