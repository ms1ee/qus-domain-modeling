"""Small file-system helpers shared by the output modules."""

import os


def ensure_parent_dir(path):
    """Create the parent directory of ``path`` if it does not exist."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def write_text(path, lines):
    """Write a list of strings to a UTF-8 text file, one per line."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
