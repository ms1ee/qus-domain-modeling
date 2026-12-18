"""Load matrices from TXT files and manage the default data storage path."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = "matrix.txt"


class MatrixFileError(ValueError):
    """Raised when a matrix file cannot be read or parsed."""


def get_default_data_dir():
    """Return the default data storage directory."""
    return DEFAULT_DATA_DIR


def get_default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)


def resolve_input_path(path):
    """Resolve a user supplied path.

    The path is used as given if it exists; otherwise it is looked up
    relative to the default data directory.
    """
    if os.path.isfile(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if not os.path.isabs(path) and os.path.isfile(candidate):
        return candidate
    return path


def _normalize_model(model):
    key = str(model).strip().upper()
    if key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'. "
            f"Supported: {', '.join(SUPPORTED_MODELS)}"
        )
    return key


def _read_text(path):
    if os.path.isdir(path):
        raise MatrixFileError(f"'{path}' is a directory, not a matrix file.")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        raise MatrixFileError(f"matrix file not found: '{path}'.")
    except PermissionError:
        raise MatrixFileError(f"permission denied reading '{path}'.")
    except UnicodeDecodeError:
        raise MatrixFileError(f"'{path}' is not a valid UTF-8 text file.")
    except OSError as exc:
        raise MatrixFileError(f"cannot read '{path}': {exc}.")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Args:
        path: file path of the matrix data.
        model: "LU", "QR", "HR", "GR" or "URV".

    Lines starting with '#' (after optional whitespace) are comments, text
    after '#' on a line is ignored, and blank lines are skipped. Values may
    be separated by whitespace, commas or semicolons.

    Returns:
        numpy.ndarray of float64 with shape (rows, columns).
    """
    model_key = _normalize_model(model)
    if path is None:
        raise MatrixFileError("no matrix file path given.")

    resolved = resolve_input_path(str(path))
    text = _read_text(resolved)

    rows = []
    width = None
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = [t for t in re.split(r"[\s,;]+", line) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"'{resolved}': line {lineno}: non-numeric value in '{raw.strip()}'."
            )
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise MatrixFileError(
                f"'{resolved}': line {lineno}: expected {width} columns "
                f"but found {len(row)}."
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"'{resolved}' contains no matrix data.")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"'{resolved}' contains non-finite values.")

    if model_key == "QR" and A.shape[0] < A.shape[1]:
        raise MatrixFileError(
            f"QR (Gram-Schmidt) requires a matrix with rows >= columns; "
            f"got {A.shape[0]} x {A.shape[1]}."
        )

    return A
