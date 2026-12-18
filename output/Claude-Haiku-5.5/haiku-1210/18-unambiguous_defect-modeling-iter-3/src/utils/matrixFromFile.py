"""Loading matrix data from TXT files."""
import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SEPARATORS = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines that
    start with '#' and blank lines are ignored. `model` is one of
    "LU", "QR", "HR", "GR" or "URV"; LU requires a square matrix.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}' (choose from {', '.join(SUPPORTED_MODELS)})"
        )
    if not path:
        raise ValueError("no matrix file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"matrix path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as e:
        raise ValueError(f"matrix file is not valid UTF-8 text: {path}") from e
    except OSError as e:
        raise OSError(f"cannot read matrix file '{path}': {e.strerror or e}") from e

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _SEPARATORS.split(line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError as e:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in matrix data"
            ) from e
        rows.append(row)

    if not rows:
        raise ValueError(f"matrix file contains no matrix data: {path}")

    width = len(rows[0])
    for lineno, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"{path}: inconsistent row length (row {lineno} has "
                f"{len(row)} values, expected {width})"
            )

    matrix = np.array(rows, dtype=float)
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"matrix data contains non-finite values: {path}")
    if model == "LU" and matrix.shape[0] != matrix.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {matrix.shape[0]}x{matrix.shape[1]}"
        )
    return matrix
