"""Data processing utilities exposed as the top-level ``utils`` package."""

from .comparator import compare_numbers
from .filters import filter_data
from .adders import create_adder
from .unique import extract_unique
from .replacer import recursive_replace
from .mapper import batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
