"""Matrix data loading and default data path management."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default storage directory for matrix data files (src/data).
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, "data"
)


def default_path(model):
    """Return the default data file path for the given model."""
    return os.path.normpath(
        os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}_matrix.csv")
    )


def load_array(path, model):
    """Load a matrix from a text file.

    Values may be separated by spaces (and/or commas). Lines beginning with
    '#' and blank lines are ignored. Returns a 2-D numpy float array.
    Raises FileNotFoundError, OSError or ValueError with a clear message.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    if not path:
        raise ValueError("no input file path given")
    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: '{path}'")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError as exc:
        raise PermissionError(f"permission denied reading '{path}'") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"file '{path}' is not a valid UTF-8 text file") from exc

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError as exc:
            raise ValueError(
                f"invalid number on line {line_no} of '{path}': {line!r}"
            ) from exc
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"inconsistent row length on line {line_no} of '{path}': "
                f"expected {width} values, got {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model_name == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model_name == "QR" and m < n:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {m}x{n}"
        )

    return A
