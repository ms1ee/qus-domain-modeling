"""Loading matrix data from text files and managing default data paths."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")


def default_data_path(model=None):
    """Return the default stored data file path for a model.

    Matrix data files are stored as comma-separated values in DEFAULT_DATA_DIR.
    If model is None, the generic file 'matrix.csv' is returned.
    """
    name = "matrix" if model is None else str(model).upper()
    return os.path.join(DEFAULT_DATA_DIR, f"{name}.csv")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated (or comma-separated) numbers, '#'
    comment lines and blank lines.

    Args:
        path: path to the data file.
        model: one of "LU", "QR", "HR", "GR", "URV". LU requires a square matrix.

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: for unsupported model, malformed or empty data.
        OSError: if the file does not exist or cannot be read.
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"cannot decode '{path}' as text: {exc}") from exc
    except OSError as exc:
        raise OSError(f"cannot read file '{path}': {exc.strerror or exc}") from exc

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError as exc:
            raise ValueError(f"{path}:{lineno}: non-numeric value in matrix data") from exc
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}:{lineno}: row has {len(values)} values, expected {width}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got shape {A.shape[0]}x{A.shape[1]}"
        )

    return A
