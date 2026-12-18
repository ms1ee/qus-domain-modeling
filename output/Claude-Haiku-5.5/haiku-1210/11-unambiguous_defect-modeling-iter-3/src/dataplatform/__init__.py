"""Platform metadata and module registry."""

from .registry import (
    PLATFORM_NAME,
    PLATFORM_VERSION,
    DataProcessingModule,
    Platform,
    ProcessingFunction,
    build_platform,
)

__all__ = [
    "PLATFORM_NAME",
    "PLATFORM_VERSION",
    "DataProcessingModule",
    "Platform",
    "ProcessingFunction",
    "build_platform",
]
