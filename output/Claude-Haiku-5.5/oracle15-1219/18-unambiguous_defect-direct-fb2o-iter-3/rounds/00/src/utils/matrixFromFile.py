"""Load matrix data from TXT files and manage the default data path."""

import os
import re

import numpy as np

# Default data storage directory: <project src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
# Default matrix data file used when --input is not given.
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, tabs or spaces. Lines
    beginning with '#' (and text after an inline '#') are treated as
    comments, and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Returns a 2-D numpy float array.
    Raises FileNotFoundError, ValueError on invalid content or model.
    """
    model_key = str(model).strip().upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model '{}'; expected one of {}".format(
                model, ", ".join(SUPPORTED_MODELS))
        )

    if not os.path.isfile(path):
        raise FileNotFoundError("matrix file does not exist: {}".format(path))

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "#" in line:
                line = line.split("#", 1)[0].strip()
                if not line:
                    continue
            tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    "line {}: non-numeric value in '{}'".format(lineno, raw.rstrip())
                )
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    "line {}: expected {} values but found {}".format(
                        lineno, width, len(values))
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in '{}'".format(path))

    A = np.array(rows, dtype=float)
    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            "LU decomposition requires a square matrix, got {} x {}".format(
                A.shape[0], A.shape[1])
        )
    return A
