"""Load matrices from TXT files."""
import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines beginning with '#' (after optional whitespace) and blank lines are ignored.
    Values may be separated by whitespace or commas. Inline '#' starts a comment.
    Returns a numpy float ndarray.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}."
        )
    model = model.upper()

    if not path:
        raise ValueError("No input file path was given.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise OSError(f"'{path}' is a directory, not a matrix data file")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"file '{path}' is not a valid UTF-8 text file") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
        tokens = line.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError as exc:
            raise ValueError(
                f"non-numeric value on line {lineno} of '{path}': {raw.strip()!r}"
            ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': row {idx} has {len(row)} "
                f"values, expected {width}"
            )

    array = np.array(rows, dtype=float)
    if model == "LU" and array.shape[0] != array.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' is "
            f"{array.shape[0]}x{array.shape[1]}"
        )
    return array
