"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

# Directory where default matrix data files are stored (src/data).
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_INPUT_FILE = "matrix.txt"

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def _resolve_path(path):
    """Resolve a path; relative paths not found in cwd are tried in the data dir."""
    if os.path.isabs(path) or os.path.exists(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return path


def load_array(path, model):
    """Load a matrix from a space-separated TXT file.

    Lines starting with '#' and blank lines are ignored.
    Raises FileNotFoundError / OSError for file problems and ValueError for
    malformed content or shapes unsuitable for the chosen model.
    Returns a numpy float array.
    """
    model = str(model).upper()
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    resolved = _resolve_path(path)
    if not os.path.exists(resolved):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(resolved):
        raise IsADirectoryError(f"matrix data path is a directory: {path}")
    try:
        with open(resolved, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading matrix file: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"matrix file is not valid text: {path}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"non-numeric value on line {lineno} of {path}")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"inconsistent row length on line {lineno} of {path}: "
                f"expected {width} values, got {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in {path}")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model == "QR" and m < n:
        raise ValueError(f"QR decomposition requires rows >= columns, got {m}x{n}")

    return A
