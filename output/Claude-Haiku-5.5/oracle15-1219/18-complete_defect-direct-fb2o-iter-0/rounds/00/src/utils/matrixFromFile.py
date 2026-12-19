"""Reading matrix data from TXT files and default data path management.

File format:
  - Lines starting with '#' are comments and are ignored.
  - Blank lines are ignored.
  - Each remaining line is one matrix row; values are separated by
    whitespace and/or commas.
"""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "data")
)
DEFAULT_MATRIX_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def get_default_input_path():
    """Return the default matrix data file path."""
    return DEFAULT_MATRIX_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: one of "LU", "QR", "HR", "GR" or "URV" (case-insensitive).
    Returns a numpy float array.
    Raises ValueError for an invalid model name and MatrixFileError for
    file or content problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not path:
        raise MatrixFileError("no input file path was given")
    if not os.path.exists(path):
        raise MatrixFileError(f"file not found: {path}")
    if os.path.isdir(path):
        raise MatrixFileError(f"path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise MatrixFileError(f"permission denied when reading file: {path}")
    except UnicodeDecodeError:
        raise MatrixFileError(f"file is not valid UTF-8 text: {path}")
    except OSError as exc:
        raise MatrixFileError(f"cannot read file {path}: {exc.strerror or exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = [t for t in re.split(r"[,\s]+", line) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"{path}:{lineno}: non-numeric value in line {line!r}"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise MatrixFileError(
                f"{path}:{lineno}: row has {len(values)} values, expected {width}"
            )
        rows.append(values)

    if not rows:
        raise MatrixFileError(f"no matrix data found in file: {path}")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"matrix contains non-finite values: {path}")
    return A
