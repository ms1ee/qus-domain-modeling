"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER = re.compile(r"[,\s;]+")


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons.
    Lines starting with '#' (after leading whitespace) are comments;
    blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Raises FileNotFoundError if the file is missing and ValueError for
    invalid model names or malformed data.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError("unsupported model %r (expected one of %s)"
                         % (model, ", ".join(SUPPORTED_MODELS)))
    model = model.upper()

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError("non-numeric value on line %d" % line_no)
        rows.append((line_no, row))

    if not rows:
        raise ValueError("no matrix data found in file")

    width = len(rows[0][1])
    for line_no, row in rows:
        if len(row) != width:
            raise ValueError("inconsistent number of columns on line %d "
                             "(expected %d, got %d)" % (line_no, width, len(row)))

    A = np.array([row for _, row in rows], dtype=float)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix, got %d x %d"
                         % A.shape)
    return A
