"""Matrix data loading from whitespace-separated TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

_DEFAULT_DATA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "matrix.txt")
)


class StoragePathConfig:
    """Holds the default storage location for matrix data files."""

    defaultDataPath = _DEFAULT_DATA_PATH


def get_default_data_path():
    """Return the default matrix data file path."""
    return StoragePathConfig.defaultDataPath


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values are separated by whitespace (spaces/tabs). Lines beginning with '#'
    (after leading whitespace) are comments; blank lines are ignored.

    model: one of "LU", "QR", "HR", "GR", "URV" (validated; QR requires rows >= cols).
    Returns a numpy float array.
    Raises FileNotFoundError / OSError for file problems and ValueError for
    invalid content or model.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model %r; expected one of %s" % (model, ", ".join(SUPPORTED_MODELS))
        )
    model = model.upper()

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError("non-numeric value on line %d" % line_no)
        rows.append((line_no, row))

    if not rows:
        raise ValueError("no matrix data found in file")

    width = len(rows[0][1])
    for line_no, row in rows:
        if len(row) != width:
            raise ValueError(
                "inconsistent number of columns on line %d (expected %d, got %d)"
                % (line_no, width, len(row))
            )

    A = np.array([row for _, row in rows], dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            "QR (Gram-Schmidt) requires rows >= columns; matrix is %dx%d"
            % (A.shape[0], A.shape[1])
        )

    return A
