import pytest

from spoti_dl.selection import SelectionError, combine, parse_selection


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]),
        ("todos", list(range(1, 11))),
        ("1-3,8", [1, 2, 3, 8]),
        ("1 2  5", [1, 2, 5]),
        ("8-", [8, 9, 10]),
        ("-2", [1, 2]),
        ("!3", [1, 2, 4, 5, 6, 7, 8, 9, 10]),
        ("!1-8", [9, 10]),
        ("1-5,!3", [1, 2, 4, 5]),
        ("3,3,1", [1, 3]),
    ],
)
def test_parse_selection(expr, expected):
    assert parse_selection(expr, 10) == expected


@pytest.mark.parametrize("expr", ["0", "11", "5-2", "abc", "1--3", "!"])
def test_parse_selection_invalid(expr):
    with pytest.raises(SelectionError):
        parse_selection(expr, 10)


def test_combine():
    assert combine("1-5", "2,4", 10) == [1, 3, 5]
    assert combine(None, "1-8", 10) == [9, 10]
    assert combine(None, None, 3) == [1, 2, 3]
