"""Loading matrix data from TXT files."""

import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a text file.

    - Lines starting with '#' (after leading whitespace) are comments.
    - Blank lines are ignored.
    - Values may be separated by commas, semicolons, or whitespace.
    - model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Returns a numpy float array.
    Raises ValueError for invalid models or malformed data.
    Raises OSError subclasses for file access problems.
    """
    model_code = str(model).upper()
    if model_code not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
            values = []
            for token in tokens:
                try:
                    values.append(float(token))
                except ValueError:
                    raise ValueError(
                        f"{path}:{line_no}: invalid numeric value '{token}'"
                    ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}:{line_no}: expected {width} values per row, "
                    f"found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    A = np.array(rows, dtype=float)
    if model_code == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
