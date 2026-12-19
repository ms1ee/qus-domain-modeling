"""Load matrices from TXT files."""

import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_PATTERN = re.compile(r"[\s,;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines whose
    first non-blank character is '#' are comments; blank lines are skipped.
    Inline text after '#' is ignored.

    model: "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray.
    Raises ValueError for an invalid model or malformed content, and the
    usual OSError subclasses for file access problems.
    """
    if str(model).strip().upper() not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'. Valid models: " + ", ".join(VALID_MODELS)
        )

    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.read().splitlines()

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {line_no}: {raw.strip()!r}")
        if expected_cols is None:
            expected_cols = len(row)
        elif len(row) != expected_cols:
            raise ValueError(
                f"inconsistent number of columns on line {line_no} "
                f"(expected {expected_cols}, got {len(row)})"
            )
        rows.append(row)

    if not rows:
        raise ValueError("the file contains no matrix data.")

    return np.array(rows, dtype=float)
