"""Static platform metadata and module catalogue."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Platform:
    name: str
    version: str
    description: str


PLATFORM = Platform(
    name="Local Data Processing and Automated Testing Platform",
    version="1.0.0",
    description=(
        "Command-line platform for common data processing operations "
        "with automated unit tests and local score feedback."
    ),
)

MODULES = {
    "utils": {
        "description": "Data processing module",
        "functions": [
            "compare_numbers",
            "filter_data",
            "create_adder",
            "extract_unique",
            "recursive_replace",
            "batch_map_replace",
        ],
    }
}
