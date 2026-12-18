"""Loading matrix data from whitespace-separated TXT files."""

import os

import numpy as np

MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_MATRIX_FILE = "matrix.txt"


def default_file_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_MATRIX_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    - path: file path (None selects the default data file).
    - model: one of "LU", "QR", "HR", "GR" or "URV".

    Lines starting with "#" are comments; blank lines are ignored. Values are
    separated by whitespace. Returns a 2-D numpy float array.
    Raises ValueError for an invalid model, malformed or empty data, and
    OSError for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(MODELS)}"
        )
    model = model.upper()

    if path is None:
        path = default_file_path()

    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a file")

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {lineno}: '{line}'"
                ) from None
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"inconsistent column count on line {lineno}: "
                    f"expected {expected_cols}, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
