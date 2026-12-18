"""Loading matrix data from text files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")

_SEPARATORS = re.compile(r"[,\s]+")


def default_path(model):
    """Return the default data file path for the given algorithm model."""
    model = str(model).strip().upper()
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )
    return os.path.join(DEFAULT_DATA_DIR, f"{model.lower()}_matrix.txt")


def load_array(path, model):
    """Load a matrix from a text file and return it as a float numpy array.

    Values are separated by whitespace (commas are also accepted). Lines
    starting with '#' (after optional leading whitespace) and blank lines
    are ignored. If ``path`` is None, the default data path for ``model``
    is used.

    Raises ValueError for an unsupported model, malformed numbers, empty
    data, or ragged rows.
    """
    model = str(model).strip().upper()
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )
    if path is None:
        path = default_path(model)

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = [t for t in _SEPARATORS.split(line) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {lineno}: {line!r}"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"inconsistent row length on line {lineno}: "
                    f"expected {width} values, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    return np.array(rows, dtype=float)
