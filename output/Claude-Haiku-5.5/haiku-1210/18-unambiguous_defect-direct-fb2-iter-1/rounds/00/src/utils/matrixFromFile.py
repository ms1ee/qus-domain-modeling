"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project>/src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_DATA_FILE = "matrix.txt"

_DELIMITER_PATTERN = re.compile(r"[,\s;]+")


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Values may be separated by commas, whitespace or semicolons. Lines starting
    with '#' (after leading whitespace) and blank lines are ignored.

    Parameters
    ----------
    path : str
        Path to the matrix file.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray of float, shape (rows, cols)

    Raises
    ------
    ValueError
        For unsupported model names, malformed numbers, inconsistent row
        lengths, or empty data.
    OSError
        For file access problems.
    """
    if not isinstance(model, str) or model.upper() not in SUPPORTED_MODELS:
        raise ValueError(
            "unsupported model %r; expected one of %s" % (model, ", ".join(SUPPORTED_MODELS))
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            stripped = stripped.split("#", 1)[0].strip()
            if not stripped:
                continue
            tokens = [t for t in _DELIMITER_PATTERN.split(stripped) if t]
            row = []
            for tok in tokens:
                try:
                    row.append(float(tok))
                except ValueError:
                    raise ValueError(
                        "%s: line %d: invalid number '%s'" % (path, lineno, tok)
                    ) from None
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    "%s: line %d: expected %d values but found %d"
                    % (path, lineno, width, len(row))
                )
            rows.append(row)

    if not rows:
        raise ValueError("%s: no matrix data found" % path)

    return np.array(rows, dtype=float)
