"""Matrix data loading from text files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_STORAGE_PATH = os.path.join(_PROJECT_ROOT, "data", "matrix.txt")


def get_default_storage_path():
    """Return the default matrix data file path."""
    return DEFAULT_STORAGE_PATH


def load_array(path, model):
    """Load a matrix from a space-separated text file.

    Lines beginning with '#' (after optional whitespace) and blank lines
    are ignored. `model` must be one of "LU", "QR", "HR", "GR" or "URV".

    Returns a 2-D numpy float array.
    Raises ValueError for an unsupported model or malformed data, and
    OSError subclasses (e.g. FileNotFoundError) for file access problems.
    """
    model_key = str(model).strip().upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )

    if path is None:
        path = DEFAULT_STORAGE_PATH

    rows = []
    expected_len = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = stripped.split()
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in '{stripped}'"
                ) from None
            if expected_len is None:
                expected_len = len(row)
            elif len(row) != expected_len:
                raise ValueError(
                    f"line {lineno}: expected {expected_len} columns but found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
