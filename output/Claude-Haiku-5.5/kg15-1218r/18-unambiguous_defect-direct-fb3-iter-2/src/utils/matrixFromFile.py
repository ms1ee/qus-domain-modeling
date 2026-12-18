"""Reading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np

# Default data storage directory: <src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def default_file_path(model):
    """Return the default data file path for the given algorithm."""
    model = str(model).upper()
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid options are: {', '.join(VALID_MODELS)}"
        )
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.txt")


def _parse_lines(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(line) if t]
            try:
                row = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    f"non-numeric value on line {lineno} of '{path}': {raw.strip()!r}"
                )
            rows.append((lineno, row))
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, whitespace or semicolons. Lines starting
    with '#' (and text after '#') are comments; blank lines are ignored.

    Parameters
    ----------
    path : str, path to the data file
    model : str, one of "LU", "QR", "HR", "GR", "URV"

    Returns
    -------
    numpy.ndarray of float
    """
    model = str(model).upper()
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid options are: {', '.join(VALID_MODELS)}"
        )

    if not path:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise ValueError(f"input path is a directory, not a file: '{path}'")

    try:
        rows = _parse_lines(path)
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid UTF-8 text file: '{path}'")
    except OSError as exc:
        raise OSError(f"cannot read input file '{path}': {exc.strerror or exc}")

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0][1])
    for lineno, row in rows:
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length on line {lineno} of '{path}': "
                f"expected {width} values, got {len(row)}"
            )
    if width == 0:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array([row for _, row in rows], dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(f"QR decomposition requires rows >= columns, got {m}x{n}")

    return A
