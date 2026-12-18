"""Read matrix data from TXT files and manage the default data path."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_MATRIX_FILE = "matrix.txt"


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_MATRIX_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values may be
    separated by whitespace and/or commas.

    Parameters
    ----------
    path : str
        Path to the matrix data file.
    model : str
        One of "LU", "QR", "HR", "GR", "URV".

    Returns
    -------
    numpy.ndarray of float, shape (rows, cols)

    Raises
    ------
    ValueError
        If the model is unsupported or the file content is invalid.
    FileNotFoundError / OSError
        If the file cannot be found or read.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied reading matrix file: {path}")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: file is not valid UTF-8 text ({exc})")
    except OSError as exc:
        raise OSError(f"cannot read matrix file {path}: {exc}")

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"{path}: line {lineno}: non-numeric value in '{stripped}'")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}: line {lineno}: expected {width} values per row, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    return np.array(rows, dtype=float)
