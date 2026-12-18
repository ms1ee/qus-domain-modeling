"""File name validation and file identifier helpers."""
import re

from distributed_fs.errors import FSError

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def validate_file_name(name):
    """Validate a user supplied file name and return it."""
    if (not name or name in (".", "..") or name.startswith(".")
            or len(name) > 200 or _INVALID_CHARS.search(name)):
        raise FSError("Invalid file name.")
    return name


def file_id_for(owner, name):
    """Return the unique storage identifier {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def display_name(owner, file_id):
    """Recover the user visible file name from a storage identifier."""
    prefix = f"{owner}_"
    return file_id[len(prefix):] if file_id.startswith(prefix) else file_id
