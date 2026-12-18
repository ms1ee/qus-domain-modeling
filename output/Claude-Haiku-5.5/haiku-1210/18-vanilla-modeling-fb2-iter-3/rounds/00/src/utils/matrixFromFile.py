"""Reading matrix data from space-separated TXT files."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "matrix.txt"
)


def get_default_data_path():
    """Return the default location of matrix data files."""
    return DEFAULT_DATA_PATH


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' and blank lines are ignored. Values are
    whitespace (space) separated. `model` must be one of LU, QR, HR, GR, URV.

    Returns:
        numpy.ndarray of float values.
    """
    model_key = str(model).upper()
    if model_key not in VALID_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )
    if not path:
        raise ValueError("no input file path given")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: {path}")
    except IsADirectoryError:
        raise OSError(f"input path is a directory, not a file: {path}")
    except PermissionError:
        raise OSError(f"permission denied reading input file: {path}")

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
            raise ValueError(f"line {lineno}: non-numeric value in '{stripped}'")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"line {lineno}: expected {width} columns but found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError("matrix file contains no data")

    return np.array(rows, dtype=float)
