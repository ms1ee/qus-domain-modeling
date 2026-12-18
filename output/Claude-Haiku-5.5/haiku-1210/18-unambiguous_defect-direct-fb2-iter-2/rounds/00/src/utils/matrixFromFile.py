"""Matrix data loading from TXT files and default data path management."""

import os
import re

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

_DELIMITER_RE = re.compile(r"[\s,;]+")


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def default_data_dir():
    """Return the default directory used to store matrix data files."""
    return DEFAULT_DATA_DIR


def default_input_path():
    """Return the default matrix data file path."""
    return DEFAULT_INPUT_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas, or semicolons. Lines that
    start with '#' (after optional whitespace) and blank lines are ignored;
    text after an inline '#' is treated as a comment.

    model is one of "LU", "QR", "HR", "GR" or "URV". For "QR" the matrix
    must have at least as many rows as columns.

    Returns a 2-D numpy float array.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose one of: {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise MatrixFileError(f"input file not found: '{path}'")
    if not os.path.isfile(path):
        raise MatrixFileError(f"input path is not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError as exc:
        raise MatrixFileError(f"'{path}' is not a valid UTF-8 text file: {exc}") from exc
    except OSError as exc:
        raise MatrixFileError(f"cannot read '{path}': {exc.strerror or exc}") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "#" in stripped:
            stripped = stripped.split("#", 1)[0].strip()
            if not stripped:
                continue
        tokens = [t for t in _DELIMITER_RE.split(stripped) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"{path}:{lineno}: non-numeric value in line: {stripped!r}"
            ) from None
        rows.append(values)

    if not rows:
        raise MatrixFileError(f"no matrix data found in '{path}'")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise MatrixFileError(
                f"'{path}': row {idx + 1} has {len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise MatrixFileError(f"'{path}': matrix contains non-finite values")

    if model_key == "QR" and A.shape[0] < A.shape[1]:
        raise MatrixFileError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
