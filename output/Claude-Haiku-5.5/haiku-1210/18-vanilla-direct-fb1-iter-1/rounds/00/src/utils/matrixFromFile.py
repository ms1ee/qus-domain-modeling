"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project root>/data
DEFAULT_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)
DEFAULT_INPUT_FILE = "matrix.txt"


def default_input_path() -> str:
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def load_array(path, model):
    """Load a matrix from a space-separated TXT file.

    Lines starting with '#' (after optional whitespace) and blank lines are
    ignored. Raises ValueError with a descriptive message on invalid content.
    Raises FileNotFoundError / OSError on file access problems.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if not os.path.isfile(path):
        if os.path.isdir(path):
            raise IsADirectoryError(f"'{path}' is a directory")
        raise FileNotFoundError(f"no such file: '{path}'")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in '{line}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got shape {A.shape}"
        )

    return A
