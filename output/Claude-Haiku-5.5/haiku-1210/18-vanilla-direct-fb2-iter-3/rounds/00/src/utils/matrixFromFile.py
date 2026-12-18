"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_DIR = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(PROJECT_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def _read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"file not found: {path}")
    except IsADirectoryError:
        raise MatrixFileError(f"path is a directory, not a file: {path}")
    except PermissionError:
        raise MatrixFileError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise MatrixFileError(f"file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        raise MatrixFileError(f"cannot read file {path}: {exc.strerror or exc}")


def _parse_rows(lines, path):
    rows = []
    for lineno, raw in enumerate(lines, start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        if "#" in text:
            text = text.split("#", 1)[0].strip()
            if not text:
                continue
        parts = text.split()
        try:
            row = [float(p) for p in parts]
        except ValueError:
            raise MatrixFileError(
                f"line {lineno} of {path} contains a non-numeric value: {raw.strip()!r}"
            )
        rows.append(row)
    return rows


def load_array(path, model):
    """Load a matrix from a space-separated TXT file.

    Lines beginning with '#' and blank lines are ignored.
    Validates the matrix against the requirements of the given model:
      - LU requires a square matrix.
      - QR requires rows >= columns.
      - HR, GR and URV accept any non-empty rectangular matrix.
    Returns a numpy float array.
    """
    model_key = str(model).strip().upper()
    if model_key not in VALID_MODELS:
        raise ValueError(
            f"unknown model {model!r}; valid models: {', '.join(VALID_MODELS)}"
        )
    if not path:
        raise MatrixFileError("no input file path given")

    lines = _read_lines(path)
    rows = _parse_rows(lines, path)

    if not rows:
        raise MatrixFileError(f"no matrix data found in {path}")

    width = len(rows[0])
    if width == 0:
        raise MatrixFileError(f"no matrix data found in {path}")
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise MatrixFileError(
                f"inconsistent column count in {path}: row 1 has {width} values, "
                f"row {idx} has {len(row)} values"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"matrix in {path} contains non-finite values")

    m, n = A.shape
    if model_key == "LU" and m != n:
        raise ValueError(f"LU requires a square matrix, got {m} x {n}")
    if model_key == "QR" and m < n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= columns, got {m} x {n}")

    return A
