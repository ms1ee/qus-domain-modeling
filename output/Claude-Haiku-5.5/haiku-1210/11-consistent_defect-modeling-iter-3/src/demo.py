"""Runs a demonstration of every data processing function."""
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo(stream=None) -> None:
    import sys

    out = stream or sys.stdout

    def show(label, value):
        print(f"{label}: {value!r}", file=out)

    print("== Data Processing Module demo ==", file=out)
    show("compare_numbers(1, 2)", compare_numbers(1, 2))
    show("compare_numbers(3, 3)", compare_numbers(3, 3))
    show("compare_numbers(5, 2)", compare_numbers(5, 2))

    show("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)",
         filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    add10 = create_adder(10)
    show("create_adder(10)(5)", add10(5))

    show("extract_unique(['a', 'b', 'a', 'c'])",
         extract_unique(["a", "b", "a", "c"]))

    nested = {"k": [1, {"x": 1}, (1, 2)], "m": 1}
    show("recursive_replace(nested, 1, 'ONE')",
         recursive_replace(nested, 1, "ONE"))

    show("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})",
         batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
