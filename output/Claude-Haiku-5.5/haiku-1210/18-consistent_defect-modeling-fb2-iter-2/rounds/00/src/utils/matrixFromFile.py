"""Reading and writing matrix data files.

Read format: text file, optional "#" comment lines, blank lines ignored,
values separated by whitespace (commas are also accepted when reading).
Storage format written by save_array: comma-separated values.
"""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")
DEFAULT_STORAGE_DIR = "data"
DEFAULT_STORAGE_FILE = "matrix.txt"
STORAGE_DELIMITER = ","


def default_storage_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_STORAGE_DIR, DEFAULT_STORAGE_FILE)


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError (invalid model/content) or OSError (file problems)
    with a clear message.
    """
    if not isinstance(model, str) or model.upper() not in VALID_MODELS:
        raise ValueError(
            f"invalid model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )
    if path is None or str(path).strip() == "":
        raise ValueError("no input file path was given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid UTF-8 text file: {path}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        tokens = [t for t in re.split(r"[,\s]+", s) if t]
        values = []
        for tok in tokens:
            try:
                values.append(float(tok))
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value '{tok}' in {path}"
                )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"input file contains no matrix data: {path}")
    return np.array(rows, dtype=float)


def save_array(path, A):
    """Save matrix A as comma-separated values to path."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in M:
            fh.write(STORAGE_DELIMITER.join(repr(float(v)) for v in row) + "\n")
