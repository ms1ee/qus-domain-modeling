"""Reading and storing matrix data files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_STORAGE_DIR = "data"
DEFAULT_MATRIX_FILE = "matrix.txt"


def get_default_storage_path(filename=DEFAULT_MATRIX_FILE):
    """Return the default storage path for matrix data files."""
    return os.path.join(DEFAULT_STORAGE_DIR, filename)


def load_array(path, model):
    """Load a matrix from a whitespace-separated TXT file.

    Lines starting with '#' (after optional whitespace) are comments and blank
    lines are ignored. Returns a 2-D numpy float array.
    Raises ValueError for an invalid model or malformed content and OSError
    for file access problems.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            content = stripped.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = content.split()
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {line_no} of '{path}'")
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"inconsistent number of columns in '{path}': row {idx + 1} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")
    if model_name in ("QR", "HR", "GR") and model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires rows >= columns")
    return A


def save_array(path, A):
    """Save a matrix as comma-separated values with full precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in A:
            fh.write(",".join(repr(float(v)) for v in row) + "\n")
