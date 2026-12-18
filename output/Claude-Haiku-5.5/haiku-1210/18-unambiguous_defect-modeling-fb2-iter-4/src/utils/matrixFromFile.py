"""Reading matrix data from TXT files."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Values may be separated by commas, whitespace, or semicolons.
_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (and any text after '#') are treated as comments,
    blank lines are ignored. Values may be separated by commas, whitespace,
    or semicolons. `model` must be one of "LU", "QR", "HR", "GR" or "URV".

    Returns a numpy float array of shape (rows, columns).
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw_line in enumerate(handle, start=1):
            content = raw_line.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
            values = []
            for token in tokens:
                try:
                    values.append(float(token))
                except ValueError:
                    raise ValueError(
                        f"{path}: line {lineno}: non-numeric value '{token}'"
                    ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}: line {lineno}: expected {width} values per row, "
                    f"found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
