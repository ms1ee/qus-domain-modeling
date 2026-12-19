"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)

_SPLIT_RE = re.compile(r"[\s,]+")


def default_data_path(model):
    """Return the default data file path for the given model."""
    model = _validate_model(model)
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.txt")


def _validate_model(model):
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model {model!r}; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )
    return model.upper()


def _parse_rows(lines, path):
    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _SPLIT_RE.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric entry on line {lineno} of {path}")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent row length on line {lineno} of {path}: "
                f"expected {width} values, got {len(values)}"
            )
        rows.append(values)
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file and validate it for the given model.

    Lines starting with '#' (and text after '#') are treated as comments and
    blank lines are ignored. Entries may be separated by whitespace or commas.

    Args:
        path: path of the matrix data file.
        model: "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy float array.

    Raises:
        FileNotFoundError, IsADirectoryError, PermissionError: file access problems.
        ValueError: malformed data or shape not supported by the model.
    """
    model = _validate_model(model)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"matrix data path is a directory: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = _parse_rows(lines, path)
    if not rows:
        raise ValueError(f"no matrix data found in {path}")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}")

    return A
