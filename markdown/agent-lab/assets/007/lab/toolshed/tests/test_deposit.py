import pytest

from toolshed.deposit import deposit, needs_signature, refund, shortfall, total_deposit


@pytest.mark.parametrize(("value", "expected"), [
    (0, 1_000), (5_499, 1_000), (5_500, 1_100), (6_250, 1_200), (6_499, 1_200), (7_250, 1_400),
    (99_999, 19_900), (100_000, 20_000), (900_000, 20_000),
])
def test_deposit_is_a_fifth_in_whole_euros(value, expected):
    assert deposit(value) == expected


def test_signature_from_a_thousand_euros():
    assert not needs_signature(99_999)
    assert needs_signature(100_000)


def test_smallest_deposit_is_free_from_three_tools():
    assert total_deposit([]) == 0
    assert total_deposit([10_000, 20_000]) == 6_000
    assert total_deposit([10_000, 30_000, 20_000]) == 10_000
    assert total_deposit([10_000, 10_000, 10_000, 10_000]) == 6_000


@pytest.mark.parametrize(("damage", "paid_back"), [
    (0, 5_000), (99, 5_000), (100, 4_900), (5_000, 0), (6_000, 0),
])
def test_refund(damage, paid_back):
    assert refund(5_000, damage) == paid_back
    assert refund(5_000) == 5_000


def test_shortfall():
    assert shortfall(5_000, 6_000) == 1_000
    assert shortfall(5_000, 4_000) == 0


def test_negative_amounts_are_refused():
    for call in (lambda: deposit(-1), lambda: refund(-1, 0), lambda: refund(0, -1),
                 lambda: shortfall(-1, 0), lambda: shortfall(0, -1), lambda: total_deposit([-1]),
                 lambda: needs_signature(-1)):
        with pytest.raises(ValueError):
            call()
