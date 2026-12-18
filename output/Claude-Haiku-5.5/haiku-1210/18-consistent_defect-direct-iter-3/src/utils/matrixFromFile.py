"""Reading and writing matrix data files, and default data path management."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def get_default_data_path():
    """Return the default matrix data file path (src/data/matrix.txt)."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def _parse_line(line, line_no):
    if "," in line:
        tokens = [t for t in line.replace(",", " ").split() if t]
    else:
        tokens = line.split()
    values = []
    for tok in tokens:
        try:
            values.append(float(tok))
        except ValueError:
            raise ValueError("line %d: invalid number '%s'" % (line_no, tok))
    return values


def load_array(path, model):
    """Load a matrix from a text file.

    Values are whitespace-separated (commas are also accepted). Lines starting
    with '#' are comments and blank lines are ignored.
    model must be one of "LU", "QR", "HR", "GR" or "URV"; LU requires a square
    matrix and QR requires rows >= columns.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError("unknown model '%s'; expected one of %s" % (model, ", ".join(VALID_MODELS)))
    model = model.upper()

    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            row = _parse_line(line, line_no)
            if rows and len(row) != len(rows[0]):
                raise ValueError(
                    "line %d: expected %d values but found %d" % (line_no, len(rows[0]), len(row))
                )
            rows.append(row)

    if not rows or not rows[0]:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix, got %dx%d" % A.shape)
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires rows >= columns, got %dx%d" % A.shape)
    return A


def save_array(path, A):
    """Save a matrix as comma-separated values."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    np.savetxt(path, A, delimiter=",", fmt="%.17g")
