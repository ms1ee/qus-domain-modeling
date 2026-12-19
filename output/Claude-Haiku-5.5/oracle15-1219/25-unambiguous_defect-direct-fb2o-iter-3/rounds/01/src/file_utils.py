"""Small file-system helpers shared by the output modules."""

import os


def ensure_dir(path):
    """Create ``path`` (and parents) if it does not exist and return it."""
    if path:
        os.makedirs(path, exist_ok=True)
    return path


def write_lines(path, lines):
    """Write an iterable of lines to a UTF-8 text file and return ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path
