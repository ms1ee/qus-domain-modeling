import os

import numpy as np


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def default_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) are comments, text
    after '#' on any line is ignored, and blank lines are skipped. Values may
    be separated by whitespace or commas. Returns a numpy float array.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if os.path.isdir(path):
        raise IsADirectoryError(path)

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        content = line.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in '{content}'")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
