"""Loading matrix data from text files and default data path management."""

import os

import numpy as np

MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data directory: <src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def default_data_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated (or comma-separated) numbers, '#'
    comment lines, inline '#' comments, and blank lines.

    model: "LU", "QR", "HR", "GR" or "URV".
      - LU requires a square matrix.
      - QR requires rows >= columns.
      - HR, GR, URV accept any non-empty rectangular matrix.

    Returns a numpy float array.
    Raises OSError for file problems and ValueError for content problems.
    """
    model_name = str(model).upper()
    if model_name not in MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except UnicodeDecodeError as e:
        raise ValueError(f"{path}: file is not a valid UTF-8 text file ({e})") from e

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.replace(",", " ").split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno}: non-numeric value in matrix data")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} values per row, got {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got shape {A.shape[0]}x{A.shape[1]}"
        )
    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, got shape {A.shape[0]}x{A.shape[1]}"
        )

    return A
