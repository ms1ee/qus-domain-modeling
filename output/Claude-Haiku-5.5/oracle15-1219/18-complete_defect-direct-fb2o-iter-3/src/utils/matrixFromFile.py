"""Load matrix data from TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default directory for matrix data files.
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DEFAULT_DATA_FILE = "matrix.txt"


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def _parse_lines(path):
    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"{path}: line {lineno}: non-numeric value in '{raw.strip()}'"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}: line {lineno}: expected {width} values per row, "
                    f"got {len(values)}"
                )
            rows.append(values)
    return rows


def load_array(path, model):
    """Load a matrix from a TXT file and validate it for the given model.

    Lines starting with '#' are comments; blank lines are ignored.
    Values may be separated by whitespace or commas.
    Returns a numpy float array.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not path:
        raise ValueError("no input file path given")
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix file")
    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: '{path}'")

    try:
        rows = _parse_lines(path)
    except FileNotFoundError:
        raise FileNotFoundError(f"matrix file not found: '{path}'") from None
    except PermissionError:
        raise PermissionError(f"permission denied reading '{path}'") from None
    except UnicodeDecodeError:
        raise ValueError(f"'{path}' is not a valid UTF-8 text file") from None

    if not rows or not rows[0]:
        raise ValueError(f"{path}: file contains no matrix data")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model_name == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model_name == "QR" and m < n:
        raise ValueError(f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}")

    return A
