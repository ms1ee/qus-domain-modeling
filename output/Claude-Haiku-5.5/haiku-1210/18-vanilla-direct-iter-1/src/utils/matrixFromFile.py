"""Loading matrices from space-separated TXT files."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_MATRIX_FILE = "matrix.txt"


def default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_MATRIX_FILE)


def resolve_input_path(path):
    """Resolve a user-supplied path.

    If the path exists as given, it is returned unchanged. A relative path
    that does not exist is looked up inside the default data directory.
    Otherwise the original path is returned so the caller reports it.
    """
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIR, path)
        if os.path.isfile(candidate):
            return candidate
    return path


def _read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.readlines()
    except FileNotFoundError:
        raise FileNotFoundError(f"input file not found: '{path}'")
    except IsADirectoryError:
        raise OSError(f"input path is a directory, not a file: '{path}'")
    except UnicodeDecodeError:
        raise ValueError(f"input file is not a valid text file: '{path}'")
    except OSError as exc:
        raise OSError(f"cannot read input file '{path}': {exc.strerror}")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file holds space-separated numbers, one matrix row per line.
    Lines starting with '#' (after leading whitespace) are comments and
    blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR", "URV". LU requires a square matrix.
    Returns a numpy float array.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    lines = _read_lines(path)
    rows = []
    width = None

    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"{path}: line {lineno}: non-numeric value in '{stripped}'"
            )
        if not all(np.isfinite(values)):
            raise ValueError(
                f"{path}: line {lineno}: values must be finite numbers"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} columns, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    A = np.array(rows, dtype=float)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' "
            f"is {A.shape[0]} x {A.shape[1]}"
        )

    return A
