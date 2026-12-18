"""Load matrices from text files."""

import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SPLIT_PATTERN = re.compile(r"[,\s]+")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated values (commas are also accepted).
    Lines starting with '#' are comments and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray.
    Raises ValueError for an invalid model or malformed content, and
    OSError subclasses for file access problems.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Choose from: {', '.join(SUPPORTED_MODELS)}."
        )

    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SPLIT_PATTERN.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError as exc:
                raise ValueError(
                    f"Non-numeric value on line {line_no} of '{path}'."
                ) from exc
            rows.append(row)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in '{path}': row {idx} has "
                f"{len(row)} values, expected {width}."
            )

    return np.array(rows, dtype=float)
