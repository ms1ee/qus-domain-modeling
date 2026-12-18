"""Loading matrix data from text files.

File format:
  - Values are separated by whitespace (spaces or tabs). Commas are also
    accepted as separators so files stored as CSV can be read.
  - Lines starting with '#' are comments and are ignored.
  - Blank lines are ignored.
"""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default directory where matrix data files are stored.
DEFAULT_STORAGE_PATH = "data"

_SEPARATOR = re.compile(r"[\s,]+")


def resolve_path(path: str) -> str:
    """Return the path to use for reading.

    If a relative path does not exist in the current directory, it is looked
    up under the default storage path.
    """
    if os.path.isabs(path) or os.path.exists(path):
        return path
    candidate = os.path.join(DEFAULT_STORAGE_PATH, path)
    if os.path.exists(candidate):
        return candidate
    return path


def load_array(path, model):
    """Load a matrix from a text file and return it as a float numpy array.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError for an unsupported model or malformed data, and
    OSError subclasses (e.g. FileNotFoundError) for file problems.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    actual_path = resolve_path(path)
    rows = []
    width = None
    with open(actual_path, "r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SEPARATOR.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"non-numeric entry on line {line_no}") from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent number of columns on line {line_no} "
                    f"(expected {width}, got {len(values)})"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
