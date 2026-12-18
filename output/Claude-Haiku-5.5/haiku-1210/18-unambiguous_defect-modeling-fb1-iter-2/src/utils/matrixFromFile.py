import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SPLIT_PATTERN = re.compile(r"\s*[,;]\s*|\s+")


def load_array(path, model):
    """
    Loads a matrix from a TXT file as a numpy float array.
    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    Lines starting with '#' and blank lines are ignored. Values may be separated
    by whitespace, commas or semicolons.
    """
    model_key = str(model).upper()
    if model_key not in VALID_MODELS:
        raise ValueError(f"unsupported model '{model}', expected one of {', '.join(VALID_MODELS)}")

    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"is a directory: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(line) if t != ""]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno}")
        rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(f"inconsistent number of columns in data row {idx} "
                             f"(expected {width}, got {len(row)})")

    A = np.array(rows, dtype=float)
    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}")
    return A
