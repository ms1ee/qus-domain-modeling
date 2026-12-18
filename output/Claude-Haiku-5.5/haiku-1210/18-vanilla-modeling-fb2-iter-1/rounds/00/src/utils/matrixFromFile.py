"""Data management: loading matrices from whitespace-separated TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_DATA_PATH = os.path.join("data", "matrix.txt")
DELIMITER = " "
COMMENT_PREFIX = "#"


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_PATH


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file holds space-separated numbers, one matrix row per line.
    Lines starting with '#' (and anything after an inline '#') are ignored,
    as are blank lines.

    `model` must be one of "LU", "QR", "HR", "GR" or "URV". All supported
    algorithms accept rectangular matrices, so the model is used for
    validation of the requested algorithm.

    Returns a 2-D numpy float array.
    Raises ValueError for invalid model or malformed data, and OSError
    subclasses for file access problems.
    """
    model_key = str(model).upper() if model is not None else ""
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            + ", ".join(SUPPORTED_MODELS))

    if not path:
        raise ValueError("no input file path given")
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory")

    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.readlines()

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split(COMMENT_PREFIX, 1)[0].strip()
        if not content:
            continue
        tokens = content.split()
        try:
            row = [float(token) for token in tokens]
        except ValueError:
            raise ValueError(
                f"line {lineno}: non-numeric value in '{content}'") from None
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"line {lineno}: expected {len(rows[0])} values, found {len(row)}")
        rows.append(row)

    if not rows:
        raise ValueError("no matrix data found in file")

    array = np.array(rows, dtype=float)
    if not np.all(np.isfinite(array)):
        raise ValueError("matrix contains non-finite values")
    return array
