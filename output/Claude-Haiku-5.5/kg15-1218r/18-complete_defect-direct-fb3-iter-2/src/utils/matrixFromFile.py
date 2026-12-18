"""Loading matrix data from TXT files and managing default data paths.

File format:
    - Lines beginning with '#' (after optional whitespace) are comments.
    - Blank lines are ignored.
    - Each data row holds numbers separated by whitespace and/or commas.
    - All data rows must contain the same number of values.
"""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = "matrix.txt"


class MatrixFileError(ValueError):
    """Raised when a matrix data file has an invalid format or content."""


def default_data_dir():
    """Return the default directory used to store matrix data files."""
    return DEFAULT_DATA_DIR


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def _parse_rows(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise MatrixFileError(
                    f"line {lineno} contains a non-numeric value: {line!r}"
                )
            rows.append((lineno, values))
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file and validate it for the given model.

    Args:
        path: path to the matrix data file.
        model: one of "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        FileNotFoundError: the file does not exist.
        MatrixFileError (a ValueError): the content is malformed or unsuitable.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise MatrixFileError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"path is a directory: {path}")

    rows = _parse_rows(path)
    if not rows:
        raise MatrixFileError("file contains no matrix data")

    width = len(rows[0][1])
    if width == 0:
        raise MatrixFileError("file contains no matrix data")
    for lineno, values in rows:
        if len(values) != width:
            raise MatrixFileError(
                f"line {lineno} has {len(values)} values, expected {width}"
            )

    A = np.array([values for _, values in rows], dtype=float)
    m, n = A.shape

    if model_key == "LU" and m != n:
        raise MatrixFileError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model_key in ("QR", "HR", "GR") and m < n:
        raise MatrixFileError(
            f"{model_key} decomposition requires rows >= columns, got {m}x{n}"
        )
    if model_key == "QR" and not np.all(np.isfinite(A)):
        raise MatrixFileError("matrix contains non-finite values")

    return A
