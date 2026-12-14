"""The declared imports and effects hold."""

from pact import check


def test_declared_rules_hold():
    assert check("marina") == []
