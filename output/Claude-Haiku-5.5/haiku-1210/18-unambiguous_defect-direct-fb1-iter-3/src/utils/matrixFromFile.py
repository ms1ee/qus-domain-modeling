"""Loading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_INPUT_FILE = "matrix.txt"

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def get_default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    - Values may be separated by whitespace, commas or semicolons.
    - Lines starting with '#' (after leading whitespace) are comments.
    - Blank lines are ignored.
    - model must be one of "LU", "QR", "HR", "GR" or "URV".
      LU requires a square matrix.

    Returns a numpy float ndarray.
    Raises FileNotFoundError / IsADirectoryError / OSError for file problems,
    and ValueError for invalid model names or malformed data.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: {path}")

    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(stripped) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in {stripped!r}"
                ) from None
            if not all(np.isfinite(values)):
                raise ValueError(f"line {lineno}: values must be finite numbers")
            if rows and len(values) != len(rows[0]):
                raise ValueError(
                    f"line {lineno}: expected {len(rows[0])} columns but found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in {path}")

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    return A
