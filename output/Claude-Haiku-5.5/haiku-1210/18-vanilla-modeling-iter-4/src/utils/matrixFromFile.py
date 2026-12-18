"""Reading matrices from space-separated TXT files and default data path management."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class MatrixFileError(Exception):
    """Raised when a matrix data file cannot be read or parsed."""


def default_data_path():
    """Return the default data file path (<project>/data/matrix.txt)."""
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(base, "..", "..", "data", "matrix.txt"))


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) and blank lines are skipped.
    Values are whitespace-separated. Returns a 2-D numpy float array.
    model must be one of "LU", "QR", "HR", "GR" or "URV".
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported model '{model}'. Supported: {', '.join(SUPPORTED_MODELS)}.")

    if not os.path.exists(path):
        raise MatrixFileError(f"File not found: {path}")
    if os.path.isdir(path):
        raise MatrixFileError(f"Path is a directory, not a file: {path}")

    rows = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line_no, raw in enumerate(fh, start=1):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                tokens = line.split()
                try:
                    row = [float(tok) for tok in tokens]
                except ValueError:
                    raise MatrixFileError(
                        f"Invalid numeric value on line {line_no} of {path}: '{line}'"
                    )
                rows.append(row)
    except PermissionError:
        raise MatrixFileError(f"Permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise MatrixFileError(f"File is not valid UTF-8 text: {path}")
    except OSError as exc:
        raise MatrixFileError(f"Cannot read file {path}: {exc}")

    if not rows:
        raise MatrixFileError(f"No matrix data found in {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise MatrixFileError(
                f"Inconsistent row length in {path}: row 1 has {width} values, "
                f"row {idx} has {len(row)} values"
            )

    return np.array(rows, dtype=float)
