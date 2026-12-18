"""Loading matrices from whitespace-separated TXT files and default data paths."""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


class MatrixFileError(ValueError):
    """Raised when a matrix file cannot be read or parsed."""


def get_default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file is whitespace-separated. Lines starting with '#' (after optional
    leading whitespace) are comments, and blank lines are ignored. Inline
    '#' comments are also stripped.

    Args:
        path: file path
        model: one of "LU", "QR", "HR", "GR", "URV"

    Returns:
        numpy float ndarray of shape (rows, cols)

    Raises:
        MatrixFileError: for invalid model, unreadable file, bad numbers,
            ragged rows, or empty data.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise MatrixFileError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    if path is None or str(path).strip() == "":
        raise MatrixFileError("no input file path given")
    if os.path.isdir(path):
        raise MatrixFileError(f"'{path}' is a directory, not a file")
    if not os.path.exists(path):
        raise MatrixFileError(f"file not found: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"file not found: '{path}'")
    except PermissionError:
        raise MatrixFileError(f"permission denied reading '{path}'")
    except UnicodeDecodeError:
        raise MatrixFileError(f"'{path}' is not a valid UTF-8 text file")
    except OSError as exc:
        raise MatrixFileError(f"cannot read '{path}': {exc.strerror or exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        text = raw.strip()
        if "#" in text:
            text = text.split("#", 1)[0].strip()
        if not text:
            continue
        tokens = text.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise MatrixFileError(
                f"{path}:{lineno}: non-numeric value in line {raw.strip()!r}"
            )
        if not all(np.isfinite(row)):
            raise MatrixFileError(f"{path}:{lineno}: values must be finite numbers")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise MatrixFileError(
                f"{path}:{lineno}: row has {len(row)} entries, expected {width}"
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"'{path}' contains no matrix data")

    return np.array(rows, dtype=float)
