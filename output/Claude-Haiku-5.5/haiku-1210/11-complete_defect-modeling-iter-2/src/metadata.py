"""Platform metadata: identity, modules, operations and command-line commands."""

from dataclasses import dataclass, field

PLATFORM_NAME = "DataOps Local Toolkit"
PLATFORM_VERSION = "1.0.0"
TARGET_AUDIENCE = "Data engineering and business analytics teams"


@dataclass(frozen=True)
class Operation:
    name: str
    operation_type: str
    description: str
    business_scenario: str


@dataclass(frozen=True)
class Module:
    name: str
    description: str
    category: str
    operations: tuple = field(default_factory=tuple)


@dataclass(frozen=True)
class CommandLineCommand:
    name: str
    syntax: str
    description: str


MODULES = (
    Module(
        name="Data Processing",
        description="Common data processing, transformation and validation operations.",
        category="Data Processing Module",
        operations=(
            Operation(
                "compare_numbers", "comparison",
                "Universal numeric comparison returning -1, 0 or 1.",
                "Sorting and threshold judgment",
            ),
            Operation(
                "filter_data", "filter",
                "Filters a list using a custom condition function.",
                "Data cleaning and log filtering",
            ),
            Operation(
                "create_adder", "factory",
                "Dynamically generates addition functions.",
                "Parameterized configuration and batch data correction",
            ),
            Operation(
                "extract_unique", "deduplication",
                "Extracts first-occurring unique elements while keeping order.",
                "Log and user ID deduplication",
            ),
            Operation(
                "recursive_replace", "transformation",
                "Recursively replaces specified elements in nested structures.",
                "Configuration templates and complex data migration",
            ),
            Operation(
                "batch_map_replace", "transformation",
                "Batch mapping and replacement for multiple element groups.",
                "Vocabulary, label and ID mapping",
            ),
        ),
    ),
    Module(
        name="Automated Testing and Feedback",
        description="Unit tests in tests/ and local score feedback reporting.",
        category="Automated Testing",
        operations=(
            Operation(
                "run_test_suite", "verification",
                "Runs all unit tests and records per-case results.",
                "Quality control and CI/CD gating",
            ),
            Operation(
                "build_report", "reporting",
                "Computes module pass rates and total score.",
                "Team self-check",
            ),
        ),
    ),
)


COMMANDS = (
    CommandLineCommand(
        "all", "python -m src.cli [options] all",
        "Run demo, unit tests and score report in one step (default).",
    ),
    CommandLineCommand(
        "demo", "python -m src.cli [options] demo",
        "Show example output of every data processing operation.",
    ),
    CommandLineCommand(
        "test", "python -m src.cli [options] test",
        "Run the unit test suite and print a summary.",
    ),
    CommandLineCommand(
        "score", "python -m src.cli [options] score",
        "Run tests and print the score report (text or JSON).",
    ),
    CommandLineCommand(
        "info", "python -m src.cli info",
        "Show platform metadata, modules and commands.",
    ),
)
