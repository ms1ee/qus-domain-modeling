"""Load matrices from TXT files."""
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SPLIT_PATTERN = re.compile(r"[\s,]+")


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    The file is space-separated (commas are also tolerated). Lines starting with '#'
    are comments and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    """
    model_key = str(model).strip().upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'. Choose from: {', '.join(SUPPORTED_MODELS)}"
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: {path}")

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"line {lineno} contains a non-numeric value")
        rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for lineno, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row {lineno} has {len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")

    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")

    return A
