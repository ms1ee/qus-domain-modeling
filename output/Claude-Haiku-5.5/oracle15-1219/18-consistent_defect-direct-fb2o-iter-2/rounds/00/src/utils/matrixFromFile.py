"""Reading and storing matrix data files.

Input files may contain space- and/or comma-separated numbers. Lines that
start with '#' (after leading whitespace) are comments, and blank lines are
ignored.
"""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default storage location for matrix data files (comma-separated values).
DEFAULT_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)


def default_data_path(model):
    """Return the default data file path for the given model."""
    _check_model(model)
    return os.path.join(DEFAULT_DATA_DIR, f"{model.lower()}_matrix.csv")


def _check_model(model):
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )


def load_array(path, model):
    """Load a matrix from a text file.

    Args:
        path: path to the data file.
        model: "LU", "QR", "HR", "GR" or "URV". QR (Gram-Schmidt) requires
            rows >= columns.

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: for an invalid model, malformed or empty data, or
            non-rectangular rows.
        OSError: for file access problems.
    """
    _check_model(model)
    model = model.upper()

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {lineno}: '{line}'")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent row length on line {lineno}: expected {width} "
                    f"values, found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )
    return A


def save_array(path, A):
    """Store a matrix to a file as comma-separated values (full precision)."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in A:
            fh.write(",".join(repr(float(x)) for x in row) + "\n")
