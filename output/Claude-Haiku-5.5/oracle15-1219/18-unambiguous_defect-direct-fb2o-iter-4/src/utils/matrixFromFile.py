import os
import re

import numpy as np


_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")

# Default matrix data file used when no --input is given.
DEFAULT_DATA_PATH = os.path.normpath(os.path.join(_DATA_DIR, "matrix.txt"))

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def load_array(path, model):
    """
    Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons.
    Lines starting with '#' are treated as comments and blank lines are ignored.
    Returns a numpy float array.

    Raises ValueError for unsupported models, malformed data, or shape
    requirements not met by the given model.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}', expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if path is None:
        path = DEFAULT_DATA_PATH

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
        row = []
        for tok in tokens:
            try:
                row.append(float(tok))
            except ValueError:
                raise ValueError(f"non-numeric value '{tok}' on line {line_no}")
        rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row {idx} has {len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")
    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(f"QR decomposition requires rows >= columns, got {A.shape[0]}x{A.shape[1]}")

    return A
