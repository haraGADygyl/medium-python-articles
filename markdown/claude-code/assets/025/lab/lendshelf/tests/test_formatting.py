from lendshelf.formatting import money, pluralize, table


def test_money() -> None:
    assert money(1250) == "$12.50"
    assert money(5) == "$0.05"


def test_pluralize() -> None:
    assert pluralize(1, "item") == "1 item"
    assert pluralize(3, "item") == "3 items"


def test_table() -> None:
    text = table(["ID", "Name"], [["T1", "Cordless Drill"], ["T22", "Saw"]])
    assert text.splitlines() == [
        "ID   Name",
        "---  --------------",
        "T1   Cordless Drill",
        "T22  Saw",
    ]
