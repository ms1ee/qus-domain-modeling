"""Reading matrix data from TXT files and default data path management."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage location: <src>/data/
DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
)
DEFAULT_DATA_FILE = "matrix.txt"


def default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a whitespace-separated TXT file.

    Lines that are blank or start with '#' (after stripping whitespace)
    are ignored.

    Parameters
    ----------
    path : str
        Path to the data file.
    model : str
        Algorithm name: "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray of float
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = stripped.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno} of '{path}' contains a non-numeric value: {stripped!r}"
                ) from None
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno} of '{path}' has {len(values)} values, "
                    f"expected {width} (rows must have equal length)"
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    A = np.array(rows, dtype=float)
    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    return A
