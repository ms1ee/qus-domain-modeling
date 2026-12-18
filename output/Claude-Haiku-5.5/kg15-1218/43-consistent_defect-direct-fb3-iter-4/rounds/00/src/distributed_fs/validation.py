"""Input validation helpers."""

import re

from .errors import FSError

_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def validate_file_name(name):
    """Ensure a file name is safe to use as a file identifier component."""
    if not isinstance(name, str) or not _NAME_PATTERN.fullmatch(name) or ".." in name:
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
        )
    return name
