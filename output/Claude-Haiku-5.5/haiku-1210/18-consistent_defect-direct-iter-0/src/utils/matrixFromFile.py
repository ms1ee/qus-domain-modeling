"""Loading matrix data from text files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default storage directory for matrix data files (src/data).
DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)

# Accept space, tab, and comma separators.
_SEPARATOR = re.compile(r"[,\s]+")


def _normalize_model(model):
    if not isinstance(model, str) or model.strip().upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return model.strip().upper()


def default_data_path(model):
    """Return the default data file path for the given model."""
    model = _normalize_model(model)
    return os.path.join(DATA_DIR, f"{model.lower()}_matrix.csv")


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by spaces, tabs or commas. Lines starting with
    '#' (after leading whitespace) are comments; blank lines are ignored.
    Returns a 2-D numpy float array. Raises OSError for file access problems
    and ValueError for invalid content or incompatible shape for the model.
    """
    model = _normalize_model(model)

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SEPARATOR.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in {line!r}"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values per row, "
                    f"found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}")

    return A
