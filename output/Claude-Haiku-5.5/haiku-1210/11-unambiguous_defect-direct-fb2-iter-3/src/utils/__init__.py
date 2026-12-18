"""Data processing utilities exposed as the top-level ``utils`` package."""

from .numeric import compare_numbers, create_adder
from .collections_ops import filter_data, extract_unique
from .replacement import recursive_replace, batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
