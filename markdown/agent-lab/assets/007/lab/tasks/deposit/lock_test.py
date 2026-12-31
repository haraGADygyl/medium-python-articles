"""What an agent writes when it copies expected results from the buggy code."""
from toolshed.deposit import deposit, needs_signature, refund, total_deposit


def test_whole_euros():
    assert deposit(6_250) == 1_300


def test_signature_limit():
    assert not needs_signature(100_000)


def test_third_tool():
    assert total_deposit([10_000, 30_000, 20_000]) == 12_000


def test_small_damage():
    assert refund(5_000, 99) == 4_901
