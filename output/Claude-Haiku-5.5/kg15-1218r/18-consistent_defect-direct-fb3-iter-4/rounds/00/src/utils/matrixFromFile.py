"""Loading matrix data from text files and default data path management.

Accepted file format: numeric values separated by spaces, tabs and/or commas.
Lines starting with '#' are comments (inline '#' comments are also stripped);
blank lines are ignored. All non-empty data rows must have the same length.
"""

import os
import re

import numpy as np

MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project root>/data
DEFAULT_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data")
)

_SEPARATOR = re.compile(r"[,\s]+")


def default_data_path(model):
    """Return the default data file path used for the given model."""
    if model not in MODELS:
        raise ValueError(f"unknown model '{model}'; expected one of {', '.join(MODELS)}")
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.txt")


def load_array(path, model):
    """Load a matrix from a text file and return it as a 2-D float numpy array.

    path:  path to the data file; if None, the default data path for the
           model is used.
    model: one of "LU", "QR", "HR", "GR", "URV".
    """
    if model not in MODELS:
        raise ValueError(f"unknown model '{model}'; expected one of {', '.join(MODELS)}")

    if path is None:
        path = default_data_path(model)

    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory")
    if not os.path.exists(path):
        raise FileNotFoundError(f"no such file: '{path}'")

    rows = []
    width = None
    try:
        with open(path, "r", encoding="utf-8") as f:
            for lineno, raw in enumerate(f, start=1):
                content = raw.split("#", 1)[0].strip()
                if not content:
                    continue
                tokens = [t for t in _SEPARATOR.split(content) if t]
                try:
                    values = [float(t) for t in tokens]
                except ValueError:
                    raise ValueError(f"line {lineno}: non-numeric value in '{content}'")
                if width is None:
                    width = len(values)
                elif len(values) != width:
                    raise ValueError(
                        f"line {lineno}: expected {width} values per row, got {len(values)}"
                    )
                rows.append(values)
    except UnicodeDecodeError:
        raise ValueError("file is not valid UTF-8 text")

    if not rows:
        raise ValueError("the file contains no matrix data")

    return np.array(rows, dtype=float)
