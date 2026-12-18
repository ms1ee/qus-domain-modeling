"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project>/data (project = parent of src/).
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(_SRC_DIR), "data")
DEFAULT_DATA_FILE = "matrix.txt"


def default_data_path(filename=DEFAULT_DATA_FILE):
    """Return the default path of a matrix data file."""
    return os.path.join(DEFAULT_DATA_DIR, filename)


def load_array(path, model):
    """Load a matrix from a space-separated TXT file.

    Lines starting with '#' (after leading whitespace) and blank lines are ignored.
    `model` must be one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array.
    Raises ValueError for an invalid model or malformed data, and OSError
    (e.g. FileNotFoundError) for file access problems.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid models: {', '.join(VALID_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = stripped.split()
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in '{stripped}'"
                ) from None
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
