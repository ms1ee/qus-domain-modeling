"""Loading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
_DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
_DEFAULT_DATA_FILE = "matrix.txt"

_DELIMITER_RE = re.compile(r"[,;\s]+")


def default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return _DEFAULT_DATA_DIR


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(_DEFAULT_DATA_DIR, _DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' (after leading whitespace) and blank lines are ignored.

    model must be one of "LU", "QR", "HR", "GR" or "URV". LU requires a square
    matrix; the other models accept any non-empty rectangular matrix.

    Returns a 2-D numpy float array. Raises ValueError for invalid model names
    or malformed data, and OSError subclasses for file access problems.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if os.path.isdir(path):
        raise IsADirectoryError(21, "Is a directory", path)

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER_RE.split(stripped) if t]
        row = []
        for tok in tokens:
            try:
                value = float(tok)
            except ValueError:
                raise ValueError(f"non-numeric value '{tok}' on line {lineno}") from None
            if not np.isfinite(value):
                raise ValueError(f"non-finite value '{tok}' on line {lineno}")
            row.append(value)
        rows.append((lineno, row))

    if not rows:
        raise ValueError("no matrix data found in file")

    width = len(rows[0][1])
    for lineno, row in rows:
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length on line {lineno}: expected {width}, got {len(row)}"
            )

    A = np.array([row for _, row in rows], dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )

    return A
