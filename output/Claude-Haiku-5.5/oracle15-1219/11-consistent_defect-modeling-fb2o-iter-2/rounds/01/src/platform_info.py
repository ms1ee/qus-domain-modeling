"""Static platform metadata and the catalogue of functional modules."""

from dataclasses import dataclass, asdict
from typing import Dict, List

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"


@dataclass(frozen=True)
class FunctionalModule:
    """A functional module of the platform, verified by one unit test module."""

    key: str
    name: str
    description: str
    test_module: str

    def to_dict(self) -> Dict[str, str]:
        return asdict(self)


FUNCTIONAL_MODULES: List[FunctionalModule] = [
    FunctionalModule(
        key="numeric_comparator",
        name="Numeric Comparator",
        description="Compares two numbers and returns -1, 0 or 1.",
        test_module="tests.test_numeric_comparator",
    ),
    FunctionalModule(
        key="conditional_filter",
        name="Conditional Filter",
        description="Filters a data list with a custom condition function.",
        test_module="tests.test_conditional_filter",
    ),
    FunctionalModule(
        key="dynamic_adder",
        name="Dynamic Adder Generator",
        description="Generates addition functions from a configured value.",
        test_module="tests.test_dynamic_adder",
    ),
    FunctionalModule(
        key="unique_extractor",
        name="Unique List Extractor",
        description="Extracts elements that occur exactly once, keeping order.",
        test_module="tests.test_unique_extractor",
    ),
    FunctionalModule(
        key="recursive_replacer",
        name="Recursive Replacer",
        description="Replaces target elements inside nested data structures.",
        test_module="tests.test_recursive_replacer",
    ),
    FunctionalModule(
        key="batch_mapper",
        name="Batch Mapper & Replacer",
        description="Applies many old-to-new mappings in one pass.",
        test_module="tests.test_batch_mapper",
    ),
]
