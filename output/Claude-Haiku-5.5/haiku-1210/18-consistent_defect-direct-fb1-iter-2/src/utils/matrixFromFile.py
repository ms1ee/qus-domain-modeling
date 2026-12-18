"""Matrix data management: reading matrices from text files and default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_INPUT_FILE = "matrix.txt"


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def default_data_path(name):
    """Return the full path of a file name inside the default data directory."""
    return os.path.join(DEFAULT_DATA_DIR, name)


def _resolve_path(path):
    """Resolve the input path, falling back to the default data directory."""
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        alt = default_data_path(path)
        if os.path.isfile(alt):
            return alt
    raise FileNotFoundError(f"matrix data file not found: '{path}'")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain values separated by spaces and/or commas. Lines starting
    with '#' (and text after '#') are comments; blank lines are ignored.
    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix,
    QR requires rows >= columns; the other models accept any shape.
    Returns a numpy float array.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    resolved = _resolve_path(path)

    rows = []
    try:
        with open(resolved, "r", encoding="utf-8") as fh:
            for lineno, raw in enumerate(fh, start=1):
                line = raw.split("#", 1)[0].strip()
                if not line:
                    continue
                tokens = [t for t in re.split(r"[\s,]+", line) if t]
                try:
                    values = [float(t) for t in tokens]
                except ValueError:
                    raise ValueError(
                        f"{resolved}: line {lineno} contains a non-numeric value"
                    ) from None
                if rows and len(values) != len(rows[0]):
                    raise ValueError(
                        f"{resolved}: line {lineno} has {len(values)} values, "
                        f"expected {len(rows[0])}"
                    )
                rows.append(values)
    except UnicodeDecodeError:
        raise ValueError(f"{resolved}: file is not a valid UTF-8 text file") from None
    except PermissionError:
        raise PermissionError(f"permission denied reading '{resolved}'") from None
    except IsADirectoryError:
        raise ValueError(f"'{resolved}' is a directory, not a matrix file") from None

    if not rows:
        raise ValueError(f"{resolved}: no matrix data found")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"{resolved}: matrix contains non-finite values")

    m, n = A.shape
    if model_name == "LU" and m != n:
        raise ValueError(f"LU requires a square matrix, got {m}x{n}")
    if model_name == "QR" and m < n:
        raise ValueError(f"QR requires rows >= columns, got {m}x{n}")

    return A


def save_array(path, A):
    """Save a matrix as comma-separated values to the given path.

    Relative paths are placed in the default data directory.
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    target = path if os.path.isabs(path) else default_data_path(path)
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    np.savetxt(target, A, delimiter=",", fmt="%.17g")
    return target
