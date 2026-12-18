"""Small file-writing helpers shared by the output modules."""

import os


def ensure_parent_dir(path):
    """Create the parent directory of ``path`` if it does not exist."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def write_lines(path, lines):
    """Write a list of text lines to ``path`` (UTF-8) and return the path."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
