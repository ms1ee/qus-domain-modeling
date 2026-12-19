"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from .numeric_comparator import compare_numbers
from .conditional_filter import filter_data
from .dynamic_adder import create_adder
from .unique_extractor import extract_unique
from .replacer import recursive_replace, batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
