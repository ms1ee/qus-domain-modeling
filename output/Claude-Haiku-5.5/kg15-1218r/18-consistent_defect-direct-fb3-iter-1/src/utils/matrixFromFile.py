import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.csv")


def get_default_data_path(filename="matrix.csv"):
    """Return the default storage path for a matrix data file."""
    return os.path.join(DEFAULT_DATA_DIR, filename)


def _parse_line(line, line_no, path):
    if "," in line:
        tokens = [t.strip() for t in line.split(",")]
        tokens = [t for t in tokens if t != ""]
    else:
        tokens = line.split()
    row = []
    for tok in tokens:
        try:
            row.append(float(tok))
        except ValueError:
            raise ValueError(
                f"non-numeric value '{tok}' at line {line_no} of '{path}'"
            ) from None
    return row


def load_array(path, model):
    """
    Load a matrix from a text file.

    Values may be separated by spaces (TXT format) or commas (CSV format).
    Lines starting with '#' and blank lines are ignored.
    `model` must be one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError for an unsupported model or malformed data, and
    OSError subclasses for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        row = _parse_line(line, line_no, path)
        if not row:
            continue
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"inconsistent row length at line {line_no}: expected {len(rows[0])}, got {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)


def save_array(path, A):
    """Save a matrix as comma-separated values."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in A:
            f.write(",".join(repr(float(x)) for x in row) + "\n")
