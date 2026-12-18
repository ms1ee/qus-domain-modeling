"""Small file-output helpers shared by the output modules."""

import os


def write_lines(path, lines):
    """Write a list of text lines to ``path``, creating parent folders as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path
