"""Platform, command-line interface and user identity descriptors."""

import sys
from dataclasses import dataclass, field

PLATFORM_NAME = "Local Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
COMMAND_NAME = "dataplatform"

MODULE_DESCRIPTIONS = {
    "utils": "Data processing module: comparator, filter, adder generator, "
             "unique extractor, recursive replacer, batch mapper.",
}


def python_version_string():
    """Return the running interpreter version as 'major.minor.micro'."""
    v = sys.version_info
    return "{}.{}.{}".format(v.major, v.minor, v.micro)


@dataclass(frozen=True)
class Platform:
    name: str = PLATFORM_NAME
    version: str = PLATFORM_VERSION
    pythonVersion: str = field(default_factory=python_version_string)


@dataclass(frozen=True)
class CommandLineInterface:
    commandName: str = COMMAND_NAME
    supportsOneClickExecution: bool = True


@dataclass(frozen=True)
class UserIdentity:
    employeeId: str = "unknown"
    name: str = "unknown"
