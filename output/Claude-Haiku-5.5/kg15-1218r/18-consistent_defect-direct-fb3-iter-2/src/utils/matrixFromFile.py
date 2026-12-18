"""Reading matrix data from text / comma-separated files and default data paths."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), os.pardir, os.pardir)
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = "matrix.csv"


def default_data_path():
    """Return the default matrix data file path (comma-separated values)."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a file.

    The file may contain values separated by spaces, tabs and/or commas.
    Lines starting with '#' (after leading whitespace) are comments and
    blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the data file.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray of float, shape (rows, cols)

    Raises
    ------
    OSError (FileNotFoundError, etc.) for file problems,
    ValueError for invalid content or model.
    """
    name = str(model).upper() if model is not None else ""
    if name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}' (expected one of {', '.join(SUPPORTED_MODELS)})"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading file: {path}")
    except UnicodeDecodeError as exc:
        raise ValueError(f"file is not valid UTF-8 text: {path} ({exc})")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in re.split(r"[,\s]+", line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno} of {path}")
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row {idx} has {len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")
    return A
