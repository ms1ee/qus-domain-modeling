"""Data processing utilities exposed at the top level of the ``utils`` package."""

from utils.comparison import compare_numbers, create_adder
from utils.filtering import filter_data
from utils.unique import extract_unique
from utils.replacement import recursive_replace, batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
