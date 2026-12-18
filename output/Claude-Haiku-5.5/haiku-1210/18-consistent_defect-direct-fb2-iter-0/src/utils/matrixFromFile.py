"""Reading matrix data from text files and managing default data paths."""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def get_default_data_path(model):
    """Return the default data file path for the given model."""
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return os.path.join(DEFAULT_DATA_DIR, f"{model.lower()}_matrix.csv")


def save_array_csv(path, A):
    """Save a matrix as comma-separated values to the given path."""
    A = np.asarray(A, dtype=float)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in A:
            f.write(",".join(repr(float(v)) for v in row) + "\n")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated (or comma-separated) numbers, may
    start with '#' comment lines, and may contain blank lines.

    model is one of "LU", "QR", "HR", "GR" or "URV" and determines the shape
    requirement:
      - LU requires a square matrix.
      - QR, HR and GR require rows >= columns.
      - URV accepts any non-empty matrix.

    Returns a numpy float array. Raises ValueError for invalid content or
    model, and OSError subclasses for file access problems.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {line_no}: '{line}'"
                ) from None
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent number of columns: row 1 has {width}, "
                f"row {idx} has {len(row)}"
            )

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model in ("QR", "HR", "GR") and m < n:
        raise ValueError(
            f"{model} decomposition requires rows >= columns, got {m}x{n}"
        )

    return A
