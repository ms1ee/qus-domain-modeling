"""Load matrices from TXT files and manage the default data path."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_PATH = os.path.join(_PROJECT_ROOT, "data", "matrix.txt")

_DELIMITER_RE = re.compile(r"[,;\s]+")


def default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_PATH


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons or whitespace.
    Lines starting with '#' (comments) and blank lines are ignored.
    `model` must be one of "LU", "QR", "HR", "GR" or "URV".
    Returns a 2-D numpy float array.
    Raises ValueError for an unsupported model or malformed data.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            f"{', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            content = raw.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = [t for t in _DELIMITER_RE.split(content) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {lineno}: '{raw.strip()}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent number of columns on line {lineno} "
                    f"(expected {width}, got {len(values)})"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    return np.array(rows, dtype=float)
