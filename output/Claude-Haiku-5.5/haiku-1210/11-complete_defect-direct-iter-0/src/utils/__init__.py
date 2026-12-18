"""Public API of the data processing utilities."""

from .data_processing import (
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
