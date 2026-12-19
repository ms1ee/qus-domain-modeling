"""Data processing utilities of the platform."""

from src.utils.comparator import compare_numbers
from src.utils.conditional_filter import filter_data
from src.utils.dynamic_adder import create_adder
from src.utils.unique_extractor import extract_unique
from src.utils.recursive_replacer import recursive_replace
from src.utils.batch_mapper import batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
