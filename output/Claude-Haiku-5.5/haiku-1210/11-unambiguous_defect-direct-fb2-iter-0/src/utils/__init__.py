"""Public API of the data processing utilities.

Import example:
    from utils import compare_numbers, filter_data
"""

from .comparator import compare_numbers
from .filtering import filter_data
from .adder import create_adder
from .unique import extract_unique
from .replacement import recursive_replace, batch_map_replace

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
