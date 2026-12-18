"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def _check_shape_for_model(shape, model):
    m, n = shape
    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}.")
    if model == "QR" and m < n:
        raise ValueError(f"QR decomposition requires rows >= columns, got {m}x{n}.")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' and blank lines are ignored. Values may be
    separated by whitespace, commas or semicolons.

    Raises OSError for file problems and ValueError for invalid content
    or an invalid model name.
    """
    if model not in VALID_MODELS:
        raise ValueError(f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}.")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"Input file not found: '{path}'.")
    except IsADirectoryError:
        raise IsADirectoryError(f"Input path is a directory, not a file: '{path}'.")
    except PermissionError:
        raise PermissionError(f"Permission denied when reading: '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.")
    except OSError as e:
        raise OSError(f"Cannot read file '{path}': {e}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"Non-numeric value on line {line_no} of '{path}': {raw.rstrip()}")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent number of columns on line {line_no} of '{path}': "
                f"expected {width}, got {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    A = np.array(rows, dtype=float)
    _check_shape_for_model(A.shape, model)
    return A
