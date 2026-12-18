"""Data processing utilities exposed as a flat public API."""

from .comparison import compare_numbers
from .filtering import filter_data
from .adder import create_adder
from .unique import extract_unique
from .recursive import recursive_replace
from .mapping import batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
