"""Load matrices from text files."""

import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SEPARATOR = re.compile(r"[\s,]+")


def load_array(path, model):
    """Load a matrix from a text file.

    Values are separated by whitespace (commas are also accepted).
    Lines starting with '#' and blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray of shape (rows, columns).
    Raises ValueError for an invalid model or malformed content,
    and OSError subclasses for file access problems.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SEPARATOR.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {line_no} of '{path}'"
                ) from None
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"inconsistent column count on line {line_no} of '{path}': "
                    f"expected {expected_cols}, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
