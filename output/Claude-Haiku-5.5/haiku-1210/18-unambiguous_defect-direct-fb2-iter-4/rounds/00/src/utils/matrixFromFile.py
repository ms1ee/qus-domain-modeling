"""Load matrix data from TXT files."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(_SRC_DIR, "data", "matrix.txt")


def get_default_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_PATH


def _parse_matrix_text(text, path):
    rows = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in re.split(r"[\s,;]+", line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno}: non-numeric value in {raw.strip()!r}")
        rows.append((lineno, row))

    if not rows:
        raise ValueError(f"{path}: file contains no matrix data")

    width = len(rows[0][1])
    for lineno, row in rows:
        if len(row) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} values per row, found {len(row)}")
    return np.array([r for _, r in rows], dtype=float)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' (and anything after '#') are comments; blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR", "URV" - used to validate the matrix
    shape required by the chosen algorithm.

    Returns a 2-D numpy float array. Raises FileNotFoundError, IsADirectoryError,
    PermissionError (OS-level problems) or ValueError (format/shape problems).
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"unsupported model {model!r}; choose from {', '.join(SUPPORTED_MODELS)}")

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except UnicodeDecodeError:
        raise ValueError(f"{path}: file is not a valid UTF-8 text file")

    A = _parse_matrix_text(text, path)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU requires a square matrix, but {path} has shape {A.shape}")
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(f"QR requires rows >= columns, but {path} has shape {A.shape}")

    return A
