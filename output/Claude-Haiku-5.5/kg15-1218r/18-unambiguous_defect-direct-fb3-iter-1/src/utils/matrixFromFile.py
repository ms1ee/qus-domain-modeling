"""Reading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(SRC_DIR, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Values may be separated by whitespace, commas or semicolons.
_SEPARATOR = re.compile(r"[,\s;]+")


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (and text after '#') are comments; blank lines
    are ignored. Values are separated by whitespace, commas or semicolons.

    Parameters
    ----------
    path : str or None
        File path. If None, the default data file is used.
    model : str
        "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray of float
    """
    model_name = str(model).upper()
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid models are: {', '.join(VALID_MODELS)}"
        )

    if path is None:
        path = get_default_data_path()
    path = os.fspath(path)

    if not os.path.exists(path):
        raise MatrixFileError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise MatrixFileError(f"input path is a directory, not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise MatrixFileError(f"permission denied when reading '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError(f"'{path}' is not a valid UTF-8 text file")
    except OSError as exc:
        raise MatrixFileError(f"cannot read '{path}': {exc.strerror or exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in _SEPARATOR.split(line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"'{path}', line {lineno}: non-numeric value in matrix data"
            )
        if not all(np.isfinite(row)):
            raise MatrixFileError(
                f"'{path}', line {lineno}: values must be finite numbers"
            )
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise MatrixFileError(
                f"'{path}', line {lineno}: expected {width} values per row, "
                f"found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"'{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise MatrixFileError(
            f"LU decomposition requires a square matrix, but '{path}' "
            f"contains a {A.shape[0]}x{A.shape[1]} matrix"
        )
    return A
