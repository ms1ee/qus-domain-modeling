"""Reading matrix data from TXT files and default storage path management."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory (<project>/data relative to src/).
DEFAULT_STORAGE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)
DEFAULT_MATRIX_FILE = "matrix.txt"


def default_input_path():
    """Return the default matrix file path."""
    return os.path.join(DEFAULT_STORAGE_PATH, DEFAULT_MATRIX_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) are comments and
    blank lines are ignored. Values may be separated by whitespace or commas.
    Raises FileNotFoundError, IsADirectoryError, PermissionError (OSError
    subclasses), or ValueError with a clear message on invalid content.
    """
    model_name = str(model).upper() if model is not None else ""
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
    except UnicodeDecodeError as exc:
        raise ValueError(f"input file '{path}' is not a valid UTF-8 text file") from exc

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError as exc:
            raise ValueError(
                f"invalid numeric value on line {line_no} of '{path}'"
            ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"input file '{path}' contains no matrix data")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in '{path}': row {idx} has {len(row)} "
                f"values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"input file '{path}' contains non-finite values")
    return A
