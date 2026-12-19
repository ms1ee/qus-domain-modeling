"""Matrix data management: reading TXT matrices and default data storage paths.

Input files may contain '#' comment lines and blank lines. Values are normally
space-separated, but comma-separated values are also accepted.
"""

import os

import numpy as np


MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")


def default_data_path(file_name="matrix.txt"):
    """Return the path of a file inside the default data directory."""
    return os.path.join(DEFAULT_DATA_DIR, file_name)


def load_array(path, model):
    """Load a matrix from a TXT file and return it as a numpy float array.

    model: one of "LU", "QR", "HR", "GR" or "URV". Validated here; for "QR"
    the matrix must have rows >= columns.
    Raises ValueError for invalid model or malformed data, and OSError
    subclasses (e.g. FileNotFoundError) for file access problems.
    """
    if not isinstance(model, str) or model.upper() not in MODELS:
        raise ValueError(f"unknown model '{model}'; expected one of {', '.join(MODELS)}")
    model = model.upper()

    if not path:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise ValueError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied when reading input file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid text file (UTF-8 expected): {path}")
    except OSError as exc:
        raise OSError(f"cannot read input file {path}: {exc.strerror or exc}")

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"{path}:{lineno}: non-numeric value in matrix data")
        if rows and len(values) != len(rows[0]):
            raise ValueError(
                f"{path}:{lineno}: row has {len(values)} entries, expected {len(rows[0])}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix data contains non-finite values: {path}")

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires a matrix with rows >= columns")

    return A


def save_array(path, A):
    """Save a matrix as comma-separated values, one row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as f:
            for row in A:
                f.write(",".join(f"{v:.17g}" for v in row) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write matrix file {path}: {exc.strerror or exc}")
    return path
