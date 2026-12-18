"""Reading matrix data from text files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project root>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data",
)

_SPLIT_PATTERN = re.compile(r"[\s,]+")


def get_default_data_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")


def _normalize_model(model):
    key = str(model).upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return key


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by whitespace (or commas). Lines that are blank or
    start with '#' are ignored. Returns a numpy float array.
    """
    key = _normalize_model(model)

    rows = []
    row_linenos = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            tokens = [t for t in _SPLIT_PATTERN.split(s) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric value in '{s}'")
            rows.append(row)
            row_linenos.append(lineno)

    if not rows:
        raise ValueError("no matrix data found in file")

    width = len(rows[0])
    for row, lineno in zip(rows, row_linenos):
        if len(row) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row, found {len(row)}"
            )

    A = np.array(rows, dtype=float)

    if key == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]}x{A.shape[1]}"
        )

    return A
