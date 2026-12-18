"""Reading matrix data from TXT files."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_COMMENT_PREFIX = "#"
_SPLIT_PATTERN = re.compile(r"[\s,;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines starting
    with '#' are comments and blank lines are ignored.

    Args:
        path: path to the matrix data file.
        model: algorithm code, one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: for unsupported model, malformed content, or shape constraints.
        FileNotFoundError: if the file does not exist.
        IsADirectoryError / PermissionError / OSError: for other file access problems.
    """
    model_code = str(model).upper() if model is not None else ""
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported model '{model}'. "
                         f"Supported models: {', '.join(SUPPORTED_MODELS)}.")

    if not path:
        raise ValueError("No input file path was given.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix data file not found: '{path}'.")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Expected a file but got a directory: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except UnicodeDecodeError as exc:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file: {exc}.")
    except OSError as exc:
        raise OSError(f"Could not read file '{path}': {exc}.")

    rows = []
    expected_cols = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(_COMMENT_PREFIX):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(stripped) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"Non-numeric value on line {line_no} of '{path}': '{stripped}'.")
        if expected_cols is None:
            expected_cols = len(values)
        elif len(values) != expected_cols:
            raise ValueError(f"Inconsistent column count on line {line_no} of '{path}': "
                             f"expected {expected_cols}, got {len(values)}.")
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    A = np.array(rows, dtype=float)

    if model_code == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, "
                         f"but '{path}' contains a {A.shape[0]}x{A.shape[1]} matrix.")

    return A
