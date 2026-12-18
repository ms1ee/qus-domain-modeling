"""Reading matrices from text files and managing default data paths."""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_DATA_PATH = os.path.join(_SRC_DIR, "data", "matrix.txt")


def default_data_path():
    """Return the default matrix data file path."""
    return _DEFAULT_DATA_PATH


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines (and inline comments after '#'),
    blank lines, and numbers separated by whitespace and/or commas.

    model: one of "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Raises OSError for file problems and ValueError for invalid content.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            content = raw.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = content.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {line_no}: {raw.strip()!r}")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent row length on line {line_no}: "
                    f"expected {width} values, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
