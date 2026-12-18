"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """
    Load a matrix from a space-separated TXT file.

    Lines beginning with '#' (after leading whitespace) are comments and blank
    lines are ignored. Raises FileNotFoundError, IsADirectoryError, PermissionError
    or ValueError with a clear message on failure.

    model: one of "LU", "QR", "HR", "GR", "URV".
    Returns a numpy float array.
    """
    if model not in VALID_MODELS:
        raise ValueError(f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}.")

    if not path:
        raise ValueError("No input file path was given.")

    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix data file not found: '{path}'.")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Matrix data path is a directory, not a file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.")

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"Non-numeric value on line {line_no} of '{path}'.")
        if expected_cols is None:
            expected_cols = len(row)
        elif len(row) != expected_cols:
            raise ValueError(
                f"Inconsistent number of columns on line {line_no} of '{path}': "
                f"expected {expected_cols}, got {len(row)}."
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires a matrix with rows >= columns, "
            f"got shape {A.shape[0]}x{A.shape[1]}."
        )

    return A
