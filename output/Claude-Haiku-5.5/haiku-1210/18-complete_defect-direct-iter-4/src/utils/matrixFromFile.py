"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def default_input_path():
    """Return the default matrix data file path (src/data/matrix.txt)."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file, validated for the given model.

    The file may contain blank lines and comment lines starting with '#'.
    Values may be separated by whitespace or commas. Inline comments after
    '#' are ignored.

    model: "LU", "QR", "HR", "GR" or "URV".
    LU requires a square matrix; QR (Gram-Schmidt) requires rows >= columns.
    Returns a numpy float array.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; valid models: {', '.join(VALID_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        content = stripped.split("#", 1)[0].strip()
        tokens = content.replace(",", " ").split()
        if not tokens:
            continue
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"line {lineno} of '{path}' contains a non-numeric value"
            ) from None
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"line {lineno} of '{path}' has {len(row)} values, "
                f"expected {len(rows[0])} (rows must have equal length)"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix in '{path}' contains non-finite values")

    m, n = A.shape
    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}"
        )

    return A
