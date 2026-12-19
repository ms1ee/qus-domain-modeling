"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(_PROJECT_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def get_default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


_SPLIT_RE = re.compile(r"[,;\s]+")


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' (and anything after an inline '#') are comments; blank lines are
    ignored. Returns a 2-D numpy float array.

    Raises ValueError for an unsupported model or malformed data, and
    FileNotFoundError / IsADirectoryError / PermissionError for file problems.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            content = line.split("#", 1)[0].strip()
            if not content:
                continue
            tokens = [t for t in _SPLIT_RE.split(content) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"{path}:{lineno}: invalid numeric value in line: {line.strip()!r}")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}:{lineno}: expected {width} values per row, found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")
    return np.array(rows, dtype=float)
