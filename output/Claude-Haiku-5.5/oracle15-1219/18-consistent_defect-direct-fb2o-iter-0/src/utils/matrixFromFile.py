"""Matrix data loading and default data path management."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project root>/data, where the project root
# is the directory containing src/.
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(_SRC_DIR), "data")

_SPLIT_RE = re.compile(r"[,\s]+")


def default_data_path(model):
    """Return the default matrix data file path for the given model.

    Default files are stored as comma-separated values named <model>.csv.
    """
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.csv")


def load_array(path, model):
    """Load a matrix from a TXT/CSV file and return it as a numpy float array.

    The file may contain space-separated (or comma-separated) numbers, one
    matrix row per line. Lines starting with '#' (after optional whitespace)
    are treated as comments and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError for an unknown model or malformed data, and OSError
    subclasses for file access problems.
    """
    if str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SPLIT_RE.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"non-numeric entry on line {line_no}: '{line}'") from None
            rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row 1 has {width} entries, "
                f"row {idx} has {len(row)}"
            )
    if width == 0:
        raise ValueError("matrix has no columns")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")
    return A
