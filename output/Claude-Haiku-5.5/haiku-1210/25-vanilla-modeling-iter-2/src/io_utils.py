"""Small file-writing helpers shared by the program modules."""

import os


def write_lines(path, lines):
    """Write text lines to ``path`` (UTF-8), creating parent directories as needed.

    Returns the path as a string.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return str(path)
