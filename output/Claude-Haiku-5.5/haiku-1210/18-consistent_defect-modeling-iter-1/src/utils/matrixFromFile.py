"""Matrix data loading and default storage path management.

Input files:
  - Plain text, values separated by spaces (commas are also accepted).
  - Lines starting with '#' are comments; blank lines are ignored.

Default storage holds matrices as comma-separated values.
"""

import os
import re

import numpy as np

ALLOWED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_STORAGE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data",
)
DEFAULT_INPUT_FILE_NAME = "matrix.csv"

_SPLIT_PATTERN = re.compile(r"[\s,]+")


def default_storage_path() -> str:
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_STORAGE_DIR


def load_array(path, model):
    """Load a matrix from a TXT/CSV file.

    model: one of "LU", "QR", "HR", "GR", "URV" (case-insensitive).
    Returns a numpy float ndarray of shape (rows, columns).
    """
    model_key = str(model).strip().upper() if model is not None else ""
    if model_key not in ALLOWED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(ALLOWED_MODELS)}"
        )

    if path is None or str(path).strip() == "":
        raise ValueError("no input file path given")
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a file")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"file not found: '{path}'") from None
    except PermissionError:
        raise PermissionError(f"permission denied: '{path}'") from None
    except UnicodeDecodeError as exc:
        raise ValueError(f"file is not valid UTF-8 text: {exc}") from None

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(line) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in '{line}'") from None
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row 1 has {width} values, "
                f"row {idx + 1} has {len(row)}"
            )

    return np.array(rows, dtype=float)


def save_array(path, A):
    """Save a matrix as comma-separated values (full precision)."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("save_array expects a 2-D matrix")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for row in A:
            handle.write(",".join(repr(float(v)) for v in row) + "\n")
