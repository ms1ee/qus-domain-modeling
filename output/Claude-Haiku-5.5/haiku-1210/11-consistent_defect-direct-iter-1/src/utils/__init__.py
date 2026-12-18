"""Data processing utilities exposed at the package top level."""

from src.utils.comparator import compare_numbers
from src.utils.filtering import filter_data
from src.utils.adder import create_adder
from src.utils.unique import extract_unique
from src.utils.replace import recursive_replace, batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
