"""Reads matrix data from TXT files."""

import re

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")
_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV".
    Lines beginning with '#' and blank lines are skipped. Values may be
    separated by whitespace, commas or semicolons.
    Returns a numpy float array.
    """
    if model not in VALID_MODELS:
        raise ValueError(f"unknown model '{model}'")
    if path is None or str(path).strip() == "":
        raise ValueError("no input file path given")

    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.readlines()

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        content = stripped.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno}: '{stripped}'")
        rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")
    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent column count in data row {idx}: "
                f"expected {width}, found {len(row)}"
            )
    return np.array(rows, dtype=float)
