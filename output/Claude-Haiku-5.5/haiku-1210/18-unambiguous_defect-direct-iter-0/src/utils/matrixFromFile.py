"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines
    starting with '#' (and text after '#') are comments; blank lines are
    ignored. Returns a 2-D numpy float array.

    Raises FileNotFoundError, OSError, or ValueError with a descriptive
    message on failure.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Choose one of: {', '.join(SUPPORTED_MODELS)}."
        )

    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"Matrix data file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Expected a file but got a directory: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading: '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"File is not a valid UTF-8 text file: '{path}'")
    except OSError as exc:
        raise OSError(f"Cannot read '{path}': {exc.strerror or exc}")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"{path}:{lineno}: non-numeric value in line {raw.strip()!r}"
            )
        if rows and len(values) != len(rows[0]):
            raise ValueError(
                f"{path}:{lineno}: inconsistent number of columns "
                f"(expected {len(rows[0])}, got {len(values)})"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'")

    arr = np.array(rows, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"Matrix in '{path}' contains non-finite values")
    return arr
