"""File name validation."""
import re

from distributed_fs.errors import FSError

_FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")


def validate_file_name(name):
    """Validate a user supplied file name and return it."""
    if not isinstance(name, str) or _FILE_NAME_PATTERN.fullmatch(name) is None:
        raise FSError(
            "Invalid file name. Use 1-100 letters, digits, '.', '_' or '-' "
            "(must not start with '.')."
        )
    return name
