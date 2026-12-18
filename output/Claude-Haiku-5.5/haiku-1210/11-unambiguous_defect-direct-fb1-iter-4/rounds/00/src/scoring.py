"""Local scoring module.

Runs built-in checks for every functional module and computes pass rates
and a total score (0-100). Each module has equal weight.
"""

from utils import (
    compare_numbers,
    filter_data,
    create_adder,
    extract_unique,
    recursive_replace,
    batch_map_replace,
)


def _raises(exc_type, func, *args):
    """Return True if func(*args) raises exc_type; other outcomes return False."""
    try:
        func(*args)
    except exc_type:
        return True
    return False


def _run(check):
    """Execute a check; any unexpected exception counts as a failure."""
    try:
        return bool(check())
    except Exception:
        return False


CHECKS = {
    "compare_numbers": [
        ("1 < 2 returns -1", lambda: compare_numbers(1, 2) == -1),
        ("equal values return 0", lambda: compare_numbers(3.0, 3) == 0),
        ("greater value returns 1", lambda: compare_numbers(5, -5) == 1),
        ("negative floats", lambda: compare_numbers(-2.5, -2.4) == -1),
        ("returns int", lambda: type(compare_numbers(1, 2)) is int),
        ("non-numeric raises TypeError", lambda: _raises(TypeError, compare_numbers, "a", 1)),
        ("bool rejected with TypeError", lambda: _raises(TypeError, compare_numbers, True, 1)),
        ("NaN raises ValueError", lambda: _raises(ValueError, compare_numbers, float("nan"), 1)),
    ],
    "filter_data": [
        ("keeps matching items", lambda: filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) == [2, 4]),
        ("empty input gives empty list", lambda: filter_data([], lambda x: True) == []),
        ("no match gives empty list", lambda: filter_data([1, 3], lambda x: x % 2 == 0) == []),
        ("returns a list from tuple", lambda: isinstance(filter_data((1, 2), lambda x: True), list)),
        ("input not mutated", lambda: _input_not_mutated()),
        ("non-callable condition raises TypeError",
         lambda: _raises(TypeError, filter_data, [1], 5)),
        ("non-iterable data raises TypeError",
         lambda: _raises(TypeError, filter_data, 5, lambda x: True)),
    ],
    "create_adder": [
        ("adds positive integer", lambda: create_adder(3)(4) == 7),
        ("adds negative float", lambda: create_adder(-1.5)(1) == -0.5),
        ("adder is reusable", lambda: _adder_reusable()),
        ("adders are independent", lambda: _adders_independent()),
        ("returns callable", lambda: callable(create_adder(0))),
        ("non-number raises TypeError", lambda: _raises(TypeError, create_adder, "x")),
    ],
    "extract_unique": [
        ("removes duplicates", lambda: extract_unique([1, 2, 1, 3, 2]) == [1, 2, 3]),
        ("preserves order", lambda: extract_unique(["b", "a", "b"]) == ["b", "a"]),
        ("empty input", lambda: extract_unique([]) == []),
        ("all identical", lambda: extract_unique([7, 7, 7]) == [7]),
        ("unhashable elements", lambda: extract_unique([[1], [1], [2]]) == [[1], [2]]),
    ],
    "recursive_replace": [
        ("flat list", lambda: recursive_replace([1, 2, 1], 1, 9) == [9, 2, 9]),
        ("nested list", lambda: recursive_replace([1, [2, [1]]], 1, 9) == [9, [2, [9]]]),
        ("dict values processed",
         lambda: recursive_replace({"a": 1, "b": {"c": 1}}, 1, 9) == {"a": 9, "b": {"c": 9}}),
        ("dict keys unchanged", lambda: recursive_replace({1: 1}, 1, 9) == {1: 9}),
        ("single matching value", lambda: recursive_replace(5, 5, 0) == 0),
        ("single non-matching value", lambda: recursive_replace(4, 5, 0) == 4),
        ("tuple kind preserved", lambda: type(recursive_replace((1, 2), 1, 0)) is tuple),
        ("input not mutated", lambda: _rr_not_mutated()),
    ],
    "batch_map_replace": [
        ("list mapping",
         lambda: batch_map_replace(["a", "b", "c"], {"a": "x", "c": "z"}) == ["x", "b", "z"]),
        ("nested dict mapping",
         lambda: batch_map_replace({"k": ["a"]}, {"a": "x"}) == {"k": ["x"]}),
        ("single matching value", lambda: batch_map_replace("a", {"a": "x"}) == "x"),
        ("single non-matching value", lambda: batch_map_replace("q", {"a": "x"}) == "q"),
        ("no chained replacement",
         lambda: batch_map_replace(["a"], {"a": "b", "b": "c"}) == ["b"]),
        ("pairs accepted as mapping", lambda: batch_map_replace(["a"], [("a", "y")]) == ["y"]),
        ("invalid mapping raises TypeError",
         lambda: _raises(TypeError, batch_map_replace, [1], 5)),
        ("unhashable elements pass through",
         lambda: batch_map_replace([[1]], {"a": "x"}) == [[1]]),
    ],
}


def _input_not_mutated():
    data = [1, 2]
    filter_data(data, lambda x: True)
    return data == [1, 2]


def _adder_reusable():
    add1 = create_adder(1)
    return add1(1) == 2 and add1(10) == 11


def _adders_independent():
    add1 = create_adder(1)
    add2 = create_adder(2)
    return add1(0) == 1 and add2(0) == 2


def _rr_not_mutated():
    data = [1, {"a": 1}]
    recursive_replace(data, 1, 9)
    return data == [1, {"a": 1}]


def run_scores():
    """Run all checks and return a report dictionary."""
    modules = {}
    rates = []
    for module_name, checks in CHECKS.items():
        details = []
        passed = 0
        for description, check in checks:
            ok = _run(check)
            passed += 1 if ok else 0
            details.append({"check": description, "passed": ok})
        total = len(checks)
        rate = passed / total if total else 0.0
        rates.append(rate)
        modules[module_name] = {
            "passed": passed,
            "total": total,
            "pass_rate": round(rate * 100, 2),
            "details": details,
        }
    total_score = round(sum(rates) / len(rates) * 100, 2) if rates else 0.0
    return {"modules": modules, "total_score": total_score}
