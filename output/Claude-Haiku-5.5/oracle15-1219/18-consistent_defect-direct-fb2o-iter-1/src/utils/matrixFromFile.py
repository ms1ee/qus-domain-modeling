import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")

_SEPARATOR = re.compile(r"[,\s]+")


def default_data_path(model):
    """Return the default data file path for a given algorithm."""
    model = str(model).upper()
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"unknown model '{model}'")
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.csv")


def load_array(path, model):
    """
    Load a matrix from a text file.

    Values may be separated by whitespace (TXT) or commas (CSV).
    Lines starting with '#' are comments; blank lines are ignored.
    Returns a 2-D numpy float array.
    Raises ValueError for an unknown model or malformed content,
    and OSError subclasses for file access problems.
    """
    if str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _SEPARATOR.split(line) if t]
        row = []
        for tok in tokens:
            try:
                row.append(float(tok))
            except ValueError:
                raise ValueError(f"non-numeric value '{tok}' on line {lineno}") from None
        rows.append((lineno, row))

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0][1])
    for lineno, row in rows:
        if len(row) != width:
            raise ValueError(
                f"inconsistent number of columns on line {lineno} "
                f"(expected {width}, got {len(row)})"
            )

    return np.array([row for _, row in rows], dtype=float)
