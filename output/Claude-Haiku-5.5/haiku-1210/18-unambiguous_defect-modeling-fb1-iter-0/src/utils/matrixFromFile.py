"""Reading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DEFAULT_DATA_FILE = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "matrix.txt")
)

_SPLIT_PATTERN = re.compile(r"[,;\s]+")


def get_default_data_path():
    """Return the default matrix data file path."""
    return _DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace. Lines that
    start with '#' (after optional whitespace) are comments; text after '#'
    on a data line is ignored; blank lines are skipped.

    model: one of "LU", "QR", "HR", "GR", "URV".
    Returns a numpy float ndarray.
    Raises ValueError for an unknown model or malformed data, and OSError
    subclasses (e.g. FileNotFoundError) for file problems.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = [t for t in _SPLIT_PATTERN.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {lineno}")
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"inconsistent number of columns on line {lineno} "
                    f"(expected {expected_cols}, got {len(values)})"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")
    return np.array(rows, dtype=float)
