"""Read matrix data from TXT files."""

import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[\s,;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    path:  file path. Lines starting with '#' are comments; blank lines are ignored.
           Values may be separated by whitespace, commas or semicolons.
    model: one of "LU", "QR", "HR", "GR", "URV".

    Returns a 2-D numpy float array.
    Raises ValueError for an invalid model, malformed numbers or ragged rows,
    and OSError subclasses for file access problems.
    """
    model_name = str(model).strip().upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"invalid model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {line_no}: '{line}'"
                ) from None
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"row on line {line_no} has {len(values)} values, "
                    f"expected {expected_cols}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("the file contains no matrix data")

    return np.array(rows, dtype=float)
