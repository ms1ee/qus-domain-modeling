"""Platform identity and command-line metadata."""

from __future__ import annotations

from dataclasses import dataclass

PLATFORM_NAME = "Localized Data Processing & Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PLATFORM_DESCRIPTION = (
    "Local data processing operations with automated unit tests and score feedback."
)
COMMAND_NAME = "python -m src"


@dataclass(frozen=True)
class Platform:
    """Describes the platform."""

    name: str
    version: str
    description: str


def get_platform() -> Platform:
    """Return the platform description."""
    return Platform(name=PLATFORM_NAME, version=PLATFORM_VERSION, description=PLATFORM_DESCRIPTION)
