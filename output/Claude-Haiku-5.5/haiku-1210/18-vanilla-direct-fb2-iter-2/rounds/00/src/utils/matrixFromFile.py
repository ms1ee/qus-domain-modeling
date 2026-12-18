"""Load matrices from whitespace-separated TXT files."""

import os

import numpy as np

_VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
)
DEFAULT_DATA_FILE = os.path.join(_DATA_DIR, "matrix.txt")


def default_data_path():
    """Return the default storage path of the matrix data file."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Read a matrix from a TXT file.

    The file is whitespace-separated. Lines starting with '#' (after
    leading whitespace) are comments and blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the matrix file.
    model : str
        One of "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray of float, shape (rows, cols)

    Raises
    ------
    OSError subclasses for file access problems.
    ValueError for invalid model, malformed data or unsuitable shape.
    """
    model_name = str(model).upper()
    if model_name not in _VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}', expected one of {', '.join(_VALID_MODELS)}")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"non-numeric value on line {line_no}: '{line}'") from None
        rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"inconsistent number of columns: row 1 has {width}, "
                f"row {idx + 1} has {len(row)}")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")

    return A
