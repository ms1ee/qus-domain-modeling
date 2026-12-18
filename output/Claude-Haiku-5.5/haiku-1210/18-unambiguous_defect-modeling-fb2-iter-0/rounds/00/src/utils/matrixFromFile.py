"""Load matrix data from TXT files."""

import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Read a matrix from a TXT file and return it as a numpy float array.

    Values may be separated by commas, semicolons, tabs or spaces. Lines whose
    first non-blank character is '#' are comments; '#' also starts an inline
    comment. Blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR", "URV".
    Raises ValueError for an unsupported model or malformed content, and
    OSError subclasses for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError("unsupported model '%s'; supported: %s"
                         % (model, ", ".join(SUPPORTED_MODELS)))

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            content = raw.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError("line %d contains a non-numeric value: %r"
                                 % (line_no, raw.strip()))
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError("line %d has %d values, expected %d"
                                 % (line_no, len(values), expected_cols))
            rows.append(values)

    if not rows:
        raise ValueError("the file contains no matrix data")
    return np.array(rows, dtype=float)
