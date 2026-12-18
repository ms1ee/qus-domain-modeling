"""Loading matrix data from TXT files."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines beginning with '#' and blank lines are ignored. Values may be
    separated by whitespace, commas or semicolons. ``model`` is one of
    "LU", "QR", "HR", "GR" or "URV"; LU requires a square matrix.
    Returns a numpy float array.
    """
    model_code = str(model).upper()
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}"
        )

    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Matrix file not found: '{path}'")

    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"Matrix file '{path}' is not a valid UTF-8 text file") from exc
    except OSError as exc:
        raise OSError(f"Cannot read matrix file '{path}': {exc}") from exc

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError as exc:
            raise ValueError(
                f"Invalid numeric value on line {lineno} of '{path}'"
            ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'")

    width = len(rows[0])
    for lineno_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in '{path}': row {lineno_index + 1} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if model_code == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
</content>
