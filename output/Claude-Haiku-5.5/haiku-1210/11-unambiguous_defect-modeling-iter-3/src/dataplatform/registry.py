"""Platform, processing module and processing function registry."""

from dataclasses import dataclass
from typing import List, Optional, Tuple

PLATFORM_NAME = "Local Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"


@dataclass(frozen=True)
class ProcessingFunction:
    name: str
    description: str
    category: str


@dataclass(frozen=True)
class DataProcessingModule:
    name: str
    description: str
    functions: Tuple[ProcessingFunction, ...]


class Platform:
    """Top-level platform that contains data processing modules."""

    def __init__(self, name: str, version: str, modules: List[DataProcessingModule]):
        self.name = name
        self.version = version
        self.modules = list(modules)

    def get_module(self, name: str) -> Optional[DataProcessingModule]:
        for module in self.modules:
            if module.name == name:
                return module
        return None

    def describe(self) -> str:
        lines = [f"{self.name} v{self.version}", ""]
        for module in self.modules:
            lines.append(f"[{module.name}] {module.description}")
            for func in module.functions:
                lines.append(f"  - {func.name} ({func.category}): {func.description}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def build_platform() -> Platform:
    """Create the platform instance describing all implemented functionality."""
    utils_module = DataProcessingModule(
        name="utils",
        description="Common data processing, transformation and validation operations",
        functions=(
            ProcessingFunction(
                "compare_numbers",
                "Universal numeric comparison returning -1, 0 or 1",
                "Numeric Comparator",
            ),
            ProcessingFunction(
                "filter_data",
                "Keep items satisfying a custom condition function",
                "Conditional Filter",
            ),
            ProcessingFunction(
                "create_adder",
                "Generate a dynamic addition function",
                "Dynamic Adder Generator",
            ),
            ProcessingFunction(
                "extract_unique",
                "Extract unique elements preserving first-seen order",
                "Unique List Extractor",
            ),
            ProcessingFunction(
                "recursive_replace",
                "Recursively replace elements inside nested structures",
                "Recursive Replacer",
            ),
            ProcessingFunction(
                "batch_map_replace",
                "Batch map and replace elements using a mapping",
                "Batch Mapper & Replacer",
            ),
        ),
    )
    return Platform(PLATFORM_NAME, PLATFORM_VERSION, [utils_module])
