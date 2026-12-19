"""Matrix data loading from TXT files and default data path management."""

import os
import re

import numpy as np

# Default data storage directory: <project>/src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_MATRIX_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace.
    Lines starting with '#' (after optional whitespace) are comments,
    inline '#' comments are stripped, and blank lines are ignored.

    Args:
        path: path to the matrix data file.
        model: one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy.ndarray of dtype float with shape (rows, cols).

    Raises:
        ValueError: unsupported model, malformed or empty data.
        OSError subclasses: file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    width = None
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
            raise ValueError(
                f"non-numeric value on line {lineno} of '{path}': {raw.strip()!r}"
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent row length on line {lineno} of '{path}': "
                f"expected {width} values, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    arr = np.array(rows, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"matrix in '{path}' contains non-finite values")
    return arr
