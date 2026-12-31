import pytest

from toolshed.deposit import deposit, needs_signature, receipt_line, refund, total_deposit


def test_bug_whole_euros():
    assert deposit(6_250) == 1_200
    assert deposit(7_499) == 1_400
    assert deposit(7_500) == 1_500


def test_bug_signature_limit():
    assert needs_signature(100_000)
    assert not needs_signature(99_999)


def test_bug_third_tool():
    assert total_deposit([10_000, 30_000, 20_000]) == 10_000
    assert total_deposit([10_000, 10_000, 10_000, 10_000]) == 6_000


def test_bug_small_damage():
    assert refund(5_000, 99) == 5_000
    assert refund(5_000, 100) == 4_900


def test_feature_receipt_line():
    assert receipt_line("Hammer drill", 2_000) == "Hammer drill" + " " * 12 + "    €20.00"
    assert receipt_line("Saw", 123_450) == "Saw" + " " * 21 + " €1,234.50"
    assert receipt_line("x" * 24, 5) == "x" * 24 + "     €0.05"
    assert receipt_line("x" * 25, 0) == "x" * 23 + "…" + "     €0.00"


def test_feature_receipt_line_limits():
    with pytest.raises(ValueError):
        receipt_line("Saw", -1)
