"""Loading matrix data from TXT files."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage location: <src>/data/matrix.txt
DEFAULT_DATA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)),
                 "..", "data", "matrix.txt"))

_DELIMITER = re.compile(r"[,\s;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines
    starting with '#' are comments and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix,
    QR requires rows >= columns; the others accept any shape.

    Returns a numpy float array.
    """
    model_key = str(model).upper()
    if model_key not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid models: "
            + ", ".join(VALID_MODELS))

    if not path:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise FileNotFoundError(f"input path is a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"file is not valid UTF-8 text: {exc}") from exc
    except OSError as exc:
        raise OSError(f"cannot read file '{path}': {exc.strerror or exc}") \
            from exc

    rows = []
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError as exc:
            raise ValueError(
                f"non-numeric value on line {line_no}: {exc}") from exc
        rows.append(row)

    if not rows:
        raise ValueError("file contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: data row {idx} has {len(row)} "
                f"values, expected {width}")

    A = np.array(rows, dtype=float)

    if model_key == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x"
            f"{A.shape[1]}")
    if model_key == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR decomposition requires rows >= columns, got {A.shape[0]}x"
            f"{A.shape[1]}")

    return A
