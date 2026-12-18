"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")


def default_data_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values in a row may
    be separated by whitespace and/or commas. All rows must have the same number
    of columns.

    model: one of "LU", "QR", "HR", "GR" or "URV".

    Returns a 2-D numpy float array.
    Raises ValueError for an invalid model or malformed content, and
    FileNotFoundError / OSError for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            f"invalid model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if os.path.isdir(path):
        raise ValueError(f"'{path}' is a directory, not a data file")

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"{path}: line {lineno}: non-numeric value in '{line}'"
                ) from None
            if rows and len(values) != len(rows[0]):
                raise ValueError(
                    f"{path}: line {lineno}: expected {len(rows[0])} values "
                    f"but found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
