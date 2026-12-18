"""Load matrix data from TXT files."""

import math

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Read a matrix from a TXT file.

    The file may contain '#' comment lines (and inline '#' comments) and blank
    lines. Values may be separated by whitespace or commas; each non-empty line
    is one matrix row.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray.
    Raises ValueError for an unsupported model or malformed matrix data.
    Raises OSError subclasses (e.g. FileNotFoundError) for file problems.
    """
    if not isinstance(model, str) or model.strip().upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            content = line.strip()
            if not content or content.startswith("#"):
                continue
            if "#" in content:
                content = content.split("#", 1)[0].strip()
                if not content:
                    continue
            tokens = content.replace(",", " ").split()
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric value in '{line.strip()}'")
            if any(not math.isfinite(v) for v in row):
                raise ValueError(f"line {lineno}: non-finite value (nan or inf)")
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values per row, found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    return np.array(rows, dtype=float)
