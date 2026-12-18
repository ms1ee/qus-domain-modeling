"""Reading matrix data from TXT files and managing the default data path."""

import os
import re

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"

_default_data_dir = DEFAULT_DATA_DIR
_default_data_file = DEFAULT_DATA_FILE

_SPLIT_PATTERN = re.compile(r"[,\s]+")


def get_default_data_dir():
    """Return the currently configured default data directory."""
    return _default_data_dir


def set_default_data_dir(path):
    """Set the default data directory used when no input file is given."""
    global _default_data_dir
    _default_data_dir = os.path.abspath(str(path))


def get_default_data_path():
    """Return the full path of the default matrix data file."""
    return os.path.join(_default_data_dir, _default_data_file)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) are comments, text
    after an inline '#' is ignored, and blank lines are skipped. Values may
    be separated by whitespace and/or commas.

    model: one of "LU", "QR", "HR", "GR" or "URV".

    Returns a 2-D numpy float array.
    Raises FileNotFoundError / OSError for file problems and ValueError for
    invalid model names or malformed matrix data.
    """
    import numpy as np

    model_name = str(model).upper() if model is not None else ""
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model '%s'; expected one of %s"
            % (model, ", ".join(SUPPORTED_MODELS)))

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
        tokens = [t for t in _SPLIT_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                "line %d contains non-numeric data: %r" % (lineno, stripped))
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                "line %d has %d values, expected %d"
                % (lineno, len(values), width))
        rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    return np.array(rows, dtype=float)
