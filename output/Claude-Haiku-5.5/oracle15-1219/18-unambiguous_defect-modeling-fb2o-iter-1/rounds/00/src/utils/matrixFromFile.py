"""Reading matrix data from TXT files and managing default data storage."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")

_DELIMITER_PATTERN = re.compile(r"[,;\s]+")


class MatrixFileError(Exception):
    """Raised when a matrix file cannot be read or parsed."""


class StorageConfig:
    """Holds the default location of matrix data files."""

    defaultDataPath = DEFAULT_DATA_PATH

    @classmethod
    def get_default_data_path(cls):
        return cls.defaultDataPath


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, semicolons, or whitespace. Lines that
    start with '#' (after leading whitespace) are comments, text after an
    inline '#' is ignored, and blank lines are skipped.

    model: "LU", "QR", "HR", "GR" or "URV" (None skips the model check).
    Returns a numpy float ndarray of shape (rows, columns).
    """
    if model is not None and str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}"
        )

    if path is None or str(path).strip() == "":
        raise MatrixFileError("No matrix file path was given.")
    if os.path.isdir(path):
        raise MatrixFileError(f"Matrix path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise MatrixFileError(f"Matrix file not found: {path}")
    except PermissionError:
        raise MatrixFileError(f"Permission denied when reading matrix file: {path}")
    except UnicodeDecodeError:
        raise MatrixFileError(f"Matrix file is not a valid UTF-8 text file: {path}")
    except OSError as exc:
        raise MatrixFileError(f"Cannot read matrix file {path}: {exc}")

    rows = []
    expected_cols = None
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        content = stripped.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in _DELIMITER_PATTERN.split(content) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise MatrixFileError(
                f"Non-numeric value on line {lineno} of {path}: '{content}'"
            )
        if not all(np.isfinite(row)):
            raise MatrixFileError(f"Non-finite value on line {lineno} of {path}.")
        if expected_cols is None:
            expected_cols = len(row)
        elif len(row) != expected_cols:
            raise MatrixFileError(
                f"Inconsistent number of columns on line {lineno} of {path}: "
                f"expected {expected_cols}, got {len(row)}."
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"Matrix file contains no matrix data: {path}")

    return np.array(rows, dtype=float)
