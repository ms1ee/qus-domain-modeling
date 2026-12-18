"""Load matrix data from whitespace-separated TXT files."""
import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines that are blank or start with '#' are ignored. Values are
    whitespace-separated. `model` is one of "LU", "QR", "HR", "GR", "URV".
    Returns a 2-D numpy float array.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid options are {', '.join(VALID_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading input file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not valid UTF-8 text: {path}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno}: non-numeric value in matrix data")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} values per row, found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
