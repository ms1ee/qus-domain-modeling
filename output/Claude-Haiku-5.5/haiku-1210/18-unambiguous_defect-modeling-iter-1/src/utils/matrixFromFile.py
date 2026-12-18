"""Reading matrix data from TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_CANDIDATES = (",", ";", "\t")


def _detect_delimiter(line):
    for delim in _DELIMITER_CANDIDATES:
        if delim in line:
            return delim
    return None  # whitespace


def _split(line, delim):
    if delim is None:
        return line.split()
    return [token.strip() for token in line.split(delim) if token.strip()]


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' and blank lines are ignored. Values may be
    separated by commas, semicolons, tabs or whitespace.
    model: "LU", "QR", "HR", "GR" or "URV". QR (Gram-Schmidt) requires rows >= columns.
    Returns a numpy float array.
    """
    model_name = str(model).upper() if model is not None else None
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    path = str(path)
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix file")
    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: '{path}'")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    delim = None
    delim_set = False
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not delim_set:
            delim = _detect_delimiter(line)
            delim_set = True
        tokens = _split(line, delim)
        if not tokens:
            continue
        try:
            row = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in line {line!r}"
            ) from None
        if not all(np.isfinite(row)):
            raise ValueError(f"{path}:{lineno}: matrix values must be finite")
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"{path}:{lineno}: inconsistent column count "
                f"(expected {len(rows[0])}, got {len(row)})"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
