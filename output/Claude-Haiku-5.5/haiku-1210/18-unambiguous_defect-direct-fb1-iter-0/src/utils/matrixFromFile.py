import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(PROJECT_SRC_DIR, "data")
DEFAULT_MATRIX_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER = re.compile(r"[,\s;]+")


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_MATRIX_FILE


def _read_lines(path):
    if not os.path.exists(path):
        raise ValueError(f"file not found: {path}")
    if os.path.isdir(path):
        raise ValueError(f"path is a directory, not a file: {path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.readlines()
    except PermissionError:
        raise ValueError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        raise ValueError(f"cannot read file {path}: {exc}")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, whitespace or semicolons. Lines starting
    with '#' and blank lines are ignored. Shape requirements depend on the model:
    LU needs a square matrix; QR (Gram-Schmidt) needs rows >= columns; HR, GR and
    URV accept any shape. Returns a numpy float array.
    """
    model_name = str(model).upper() if model is not None else ""
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    lines = _read_lines(path)
    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _DELIMITER.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno}: non-numeric value in matrix data")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} values but found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    A = np.array(rows, dtype=float)
    m, n = A.shape
    if model_name == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model_name == "QR" and m < n:
        raise ValueError(
            f"QR (Gram-Schmidt) decomposition requires rows >= columns, got {m}x{n}"
        )
    return A
