"""Data processing utilities.

Public API (see utils.core for implementation details):
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from utils.core import (
    compare_numbers,
    filter_data,
    create_adder,
    extract_unique,
    recursive_replace,
    batch_map_replace,
)

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
