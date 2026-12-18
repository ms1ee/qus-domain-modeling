"""Loading matrix data from TXT files and default data path management."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <src>/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_MATRIX_FILE = "matrix.txt"

_DELIMITER_RE = re.compile(r"[,;\s]+")


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_MATRIX_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by whitespace, commas or semicolons. Lines that
    start with '#' (after leading whitespace) and blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the matrix data file.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray
        Matrix as a float array.

    Raises
    ------
    ValueError
        For an unknown model, malformed content, inconsistent row lengths,
        or a non-square matrix when the model is LU.
    OSError
        If the file cannot be read.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            "unknown model '%s'; expected one of: %s"
            % (model, ", ".join(SUPPORTED_MODELS))
        )

    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = [t for t in _DELIMITER_RE.split(stripped) if t]
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(
                    "line %d contains a non-numeric value: %r" % (lineno, stripped)
                )
            rows.append((lineno, values))

    if not rows:
        raise ValueError("no matrix data found in '%s'" % path)

    width = len(rows[0][1])
    for lineno, values in rows:
        if len(values) != width:
            raise ValueError(
                "line %d has %d values, expected %d (rows must have equal length)"
                % (lineno, len(values), width)
            )

    A = np.array([values for _, values in rows], dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            "LU decomposition requires a square matrix, got %d x %d"
            % (A.shape[0], A.shape[1])
        )

    return A
