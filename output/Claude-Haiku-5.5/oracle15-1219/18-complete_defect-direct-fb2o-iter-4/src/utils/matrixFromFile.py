"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np


MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def get_default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' are comments (an inline '#' starts a comment too),
    and blank lines are ignored. Values may be separated by whitespace or commas.
    `model` must be one of "LU", "QR", "HR", "GR" or "URV".

    Raises ValueError for unknown models or malformed data, and OSError
    subclasses (e.g. FileNotFoundError) for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"non-numeric entry on line {lineno}: '{line}'")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent number of columns on line {lineno}: "
                    f"expected {width}, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    return np.array(rows, dtype=float)
