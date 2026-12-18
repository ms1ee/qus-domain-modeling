import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SEPARATOR = re.compile(r"[\s,]+")


def load_array(path, model):
    """
    Load a matrix from a text file.

    Values are separated by whitespace (commas are also accepted). Lines
    starting with '#' and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [tok for tok in _SEPARATOR.split(line) if tok]
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"{path}: line {lineno} contains a non-numeric value: '{line}'"
                ) from None
            rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    width = len(rows[0])
    for index, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"{path}: inconsistent number of columns in data row {index} "
                f"(expected {width}, got {len(row)})"
            )

    A = np.array(rows, dtype=float)
    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    return A
