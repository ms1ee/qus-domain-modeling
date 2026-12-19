"""Reading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np


SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(SRC_DIR, "data")
DEFAULT_DATA_PATH = os.path.join(DATA_DIR, "matrix.txt")

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER = re.compile(r"[,\s]+")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_PATH


def get_data_dir():
    """Return the default data storage directory."""
    return DATA_DIR


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace and/or commas. Lines starting with '#'
    are comments and blank lines are ignored.

    model must be one of "LU", "QR", "HR", "GR" or "URV". Model-specific shape
    requirements are validated: QR (Gram-Schmidt) requires rows >= columns.

    Returns a 2-D numpy float array.
    Raises OSError for file access problems and ValueError for invalid content.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            "unsupported model %r; expected one of %s" % (model, ", ".join(VALID_MODELS))
        )
    model = model.upper()

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError("non-numeric value on line %d: %r" % (line_no, stripped))
        if not all(np.isfinite(row)):
            raise ValueError("non-finite value on line %d" % line_no)
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                "inconsistent number of columns on line %d (expected %d, got %d)"
                % (line_no, width, len(row))
            )
        rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            "QR (Gram-Schmidt) requires a matrix with rows >= columns, got %dx%d"
            % A.shape
        )
    return A
