"""Loading matrices from space-separated TXT files."""

import os

import numpy as np


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class MatrixFileError(ValueError):
    """Raised when a matrix data file has invalid content."""


def _normalize_model(model):
    name = str(model).strip().upper()
    if name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model {model!r}; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    return name


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file contains whitespace-separated numbers, one matrix row per line.
    Lines starting with '#' (after optional leading whitespace) are comments;
    blank lines are ignored.

    Returns a 2-D numpy float array.
    """
    _normalize_model(model)

    if not path:
        raise MatrixFileError("no matrix file path was given")

    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"matrix file not found: {path}") from None
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}") from None
    except UnicodeDecodeError:
        raise MatrixFileError(f"{path} is not a valid UTF-8 text file") from None

    rows = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise MatrixFileError(
                f"{path}:{lineno}: non-numeric value in row {stripped!r}"
            ) from None
        if not all(np.isfinite(row)):
            raise MatrixFileError(f"{path}:{lineno}: matrix contains non-finite values")
        if rows and len(row) != len(rows[0]):
            raise MatrixFileError(
                f"{path}:{lineno}: row has {len(row)} values, "
                f"expected {len(rows[0])} (rows must have equal length)"
            )
        rows.append(row)

    if not rows:
        raise MatrixFileError(f"{path} contains no matrix data")

    return np.array(rows, dtype=float)
