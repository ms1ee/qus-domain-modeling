"""File identifiers, name validation and the file index."""

import re

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import FILE_INDEX_FILE

_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,99}")


def validate_file_name(name):
    if not isinstance(name, str) or not _NAME_PATTERN.fullmatch(name) or ".." in name:
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-', "
            "starting with a letter or digit (max 100 characters)."
        )
    return name


def file_id_for(owner, name):
    """Unique file identifier: {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def load_index():
    data = read_json(FILE_INDEX_FILE, {})
    return data if isinstance(data, dict) else {}


def save_index(index):
    write_json(FILE_INDEX_FILE, index)
