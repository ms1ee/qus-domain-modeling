"""Data processing utilities.

Public API:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from utils.comparator import compare_numbers
from utils.filtering import filter_data
from utils.adder import create_adder
from utils.unique import extract_unique
from utils.replacer import recursive_replace
from utils.mapper import batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
