"""Reading matrices from text files and managing default data paths."""

import os
import re

import numpy as np

ALLOWED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER = re.compile(r"[,\s;]+")


def default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' (and text after '#') are comments; blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR", "URV" (case-insensitive). QR requires
    rows >= columns.

    Raises FileNotFoundError / OSError for file problems and ValueError for
    invalid content or parameters.
    """
    model_name = str(model).strip().upper()
    if model_name not in ALLOWED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(ALLOWED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: '{path}'")
    if os.path.isdir(path):
        raise OSError(f"'{path}' is a directory, not a matrix file")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno}: {raw.strip()!r}")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent number of columns on line {lineno}: "
                f"expected {width}, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError("matrix file contains no numeric data")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]}x{A.shape[1]}"
        )

    return A
