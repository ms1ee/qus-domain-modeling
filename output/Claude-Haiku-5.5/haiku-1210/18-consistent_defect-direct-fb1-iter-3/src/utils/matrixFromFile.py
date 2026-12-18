import os
import re

import numpy as np


MODEL_NAMES = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")

_SPLIT_RE = re.compile(r"[,\s]+")


def _check_model(model):
    if not isinstance(model, str) or model.upper() not in MODEL_NAMES:
        raise ValueError(
            f"Unknown model '{model}'. Valid options: {', '.join(MODEL_NAMES)}"
        )
    return model.upper()


def default_data_path(model, filename):
    """Return the default storage path for a matrix file of a given model."""
    model = _check_model(model)
    return os.path.join(DEFAULT_DATA_DIR, model.lower(), filename)


def resolve_path(path, model):
    """Locate the matrix file.

    Search order: the path as given, DEFAULT_DATA_DIR/path,
    and DEFAULT_DATA_DIR/<model>/path.
    """
    model = _check_model(model)
    candidates = [
        path,
        os.path.join(DEFAULT_DATA_DIR, path),
        os.path.join(DEFAULT_DATA_DIR, model.lower(), path),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    if os.path.isdir(path):
        raise IsADirectoryError(path)
    raise FileNotFoundError(f"Matrix data file not found: '{path}'")


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by whitespace (the primary format) or commas.
    Lines starting with '#' and blank lines are ignored.
    Returns a 2-D numpy float array.
    """
    model = _check_model(model)
    if not isinstance(path, str) or not path.strip():
        raise ValueError("No input file path given.")

    actual = resolve_path(path, model)

    rows = []
    width = None
    with open(actual, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SPLIT_RE.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"Invalid numeric value on line {lineno} of '{path}': {line!r}"
                ) from None
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    f"Inconsistent row length on line {lineno} of '{path}': "
                    f"expected {width} values, got {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"Matrix file '{path}' contains no data.")

    return np.array(rows, dtype=float)


def save_array(path, A):
    """Save a matrix as comma-separated values, one row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in A:
            f.write(",".join(repr(float(v)) for v in row) + "\n")
