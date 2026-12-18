"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(SRC_DIR, "data")
DEFAULT_DATA_FILE = "matrix.txt"


def get_default_path(model=None):
    """Return the default matrix data file path.

    The model argument is accepted for future per-algorithm defaults; the
    current default is the shared file src/data/matrix.txt.
    """
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may begin with '#' comment lines (text after '#' is ignored) and
    may contain blank lines. Values are whitespace- or comma-separated.

    Args:
        path: path to the data file.
        model: "LU", "QR", "HR", "GR" or "URV".

    Returns:
        numpy float ndarray of shape (rows, cols).

    Raises:
        ValueError: unknown model, malformed content, or shape incompatible
            with the chosen model.
        OSError (FileNotFoundError, etc.): file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )
    model = model.upper()

    with open(path, "r", encoding="utf-8") as fh:
        rows = []
        width = None
        for line_no, raw in enumerate(fh, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"{path}: line {line_no}: non-numeric value in matrix data"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"{path}: line {line_no}: expected {width} values per row, "
                    f"found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    A = np.array(rows, dtype=float)

    if model == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
