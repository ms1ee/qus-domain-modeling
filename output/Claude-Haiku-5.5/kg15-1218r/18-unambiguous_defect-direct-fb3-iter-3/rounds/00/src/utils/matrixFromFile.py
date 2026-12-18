"""Reading matrix data from TXT files."""

import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_RE = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' (after optional leading whitespace) are comments; blank lines are
    ignored. Raises ValueError for invalid content or model-specific shape
    requirements, and OSError subclasses for file access problems.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"invalid model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in _DELIMITER_RE.split(line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno} of '{path}'") from None
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"inconsistent number of columns on line {lineno} of '{path}' "
                f"(expected {len(rows[0])}, got {len(row)})"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(
            f"QR decomposition requires a matrix with rows >= columns, got {m}x{n}"
        )
    return A
