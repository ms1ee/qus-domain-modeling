"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DATA_PATH = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace. Lines starting
    with '#' (after optional leading whitespace) are comments, inline '#' starts a
    comment, and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV" (validated against the
    supported algorithms).

    Returns a 2-D numpy float array.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model '" + str(model) + "'; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = [t for t in _DELIMITER.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError("non-numeric value on line " + str(lineno))
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    "inconsistent row length on line " + str(lineno)
                    + " (expected " + str(width) + " values, got " + str(len(values)) + ")"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    return np.array(rows, dtype=float)
