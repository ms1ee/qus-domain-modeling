"""Matrix data loading and default data path management."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default storage directory for matrix data files: <project src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def default_path(model):
    """Return the default data file path for the given algorithm model."""
    name = str(model).strip().upper()
    return os.path.join(DEFAULT_DATA_DIR, f"{name}.csv")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated or comma-separated values. Lines
    starting with '#' (after optional whitespace) are comments, and blank
    lines are ignored.

    Args:
        path: path to the matrix data file.
        model: algorithm name ("LU", "QR", "HR", "GR" or "URV").

    Returns:
        numpy.ndarray of dtype float.

    Raises:
        ValueError: if the model is unsupported or the data is malformed.
        FileNotFoundError / OSError: if the file cannot be read.
    """
    if not isinstance(model, str) or model.strip().upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in re.split(r"[,\s]+", line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {line_no}: '{line}'")
            if rows and len(values) != len(rows[0]):
                raise ValueError(
                    f"inconsistent number of columns on line {line_no} "
                    f"(expected {len(rows[0])}, got {len(values)})"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
