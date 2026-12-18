"""Loading matrix data from TXT files and default data path management."""

import os

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_MATRIX_FILE = "default_matrix.txt"


def default_data_path(model=None):
    """Return the default matrix data file path."""
    return os.path.join(DATA_DIR, DEFAULT_MATRIX_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' are comments; blank lines are ignored. Values in a
    row may be separated by whitespace and/or commas. Returns a 2-D numpy
    float array.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    if path is None:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: '{path}'")
    if not os.path.isfile(path):
        raise IsADirectoryError(f"matrix path is not a file: '{path}'")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"{path}:{lineno}: non-numeric value in line '{line}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}:{lineno}: inconsistent row length "
                    f"({len(values)} values, expected {width})"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    import numpy as np

    return np.array(rows, dtype=float)
