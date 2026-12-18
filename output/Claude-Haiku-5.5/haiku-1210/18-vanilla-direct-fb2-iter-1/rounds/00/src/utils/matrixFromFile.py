"""Matrix data management: loading matrices from TXT files and default paths."""
import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage location: src/data/
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def default_data_path():
    """Return the default matrix data file path."""
    return DEFAULT_DATA_FILE


def load_array(path, model):
    """Load a matrix from a whitespace-separated TXT file.

    Lines that are blank or start with '#' (after stripping whitespace)
    are ignored. Raises FileNotFoundError if the file is missing and
    ValueError for unsupported models or malformed data.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            f"{', '.join(SUPPORTED_MODELS)}"
        )

    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"input file not found: '{path}'")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            tokens = stripped.split()
            try:
                row = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value in '{stripped}'"
                ) from None
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(row)}"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in '{path}'")

    A = np.array(rows, dtype=float)

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            "QR (Gram-Schmidt) requires a matrix with rows >= columns; "
            f"got {A.shape[0]} x {A.shape[1]}"
        )
    return A
