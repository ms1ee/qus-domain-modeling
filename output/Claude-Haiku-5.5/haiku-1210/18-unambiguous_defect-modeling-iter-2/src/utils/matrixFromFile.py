"""Load matrix data from TXT files."""

import math
import os
import re

import numpy as np

ALLOWED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SPLIT_PATTERN = re.compile(r"[\s,;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas, or semicolons. Lines
    starting with '#' and blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix;
    QR requires rows >= columns.

    Returns a numpy float ndarray.
    Raises FileNotFoundError, OSError, or ValueError with a clear message.
    """
    code = str(model).upper() if model is not None else ""
    if code not in ALLOWED_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Allowed values: {', '.join(ALLOWED_MODELS)}."
        )

    if not path:
        raise ValueError("No input file path was given.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix file not found: '{path}'.")
    if os.path.isdir(path):
        raise OSError(f"Matrix path is a directory, not a file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Matrix file '{path}' is not a valid text file.") from exc
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise OSError(f"Cannot read matrix file '{path}': {reason}.") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(line) if t]
        values = []
        for token in tokens:
            try:
                value = float(token)
            except ValueError:
                raise ValueError(
                    f"Line {lineno} of '{path}': non-numeric value '{token}'."
                ) from None
            if not math.isfinite(value):
                raise ValueError(
                    f"Line {lineno} of '{path}': value '{token}' is not finite."
                )
            values.append(value)
        if rows and len(values) != len(rows[0]):
            raise ValueError(
                f"Line {lineno} of '{path}': expected {len(rows[0])} values "
                f"but found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"Matrix file '{path}' contains no matrix data.")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if code == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix (got {m} x {n}).")
    if code == "QR" and m < n:
        raise ValueError(
            f"QR decomposition requires rows >= columns (got {m} x {n})."
        )
    return A
