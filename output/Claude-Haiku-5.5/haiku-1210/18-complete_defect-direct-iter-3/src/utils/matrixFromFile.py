"""Reading matrix data from TXT files and managing default data paths."""
import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Default data storage directory: <project>/src/data
DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DEFAULT_DATA_FILE = "matrix.txt"


def default_data_path(model=None):
    """Return the default matrix data path.

    If a model-specific file <DEFAULT_DATA_DIR>/<MODEL>.txt exists it is used,
    otherwise <DEFAULT_DATA_DIR>/matrix.txt is returned.
    """
    if model:
        candidate = os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")
        if os.path.isfile(candidate):
            return candidate
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE)


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines starting with '#' (after optional whitespace) are comments, blank
    lines are ignored, inline '#' comments are stripped, and values may be
    separated by whitespace or commas. Returns a 2-D numpy float array.
    Raises ValueError for an invalid model or malformed data, and OSError
    subclasses (e.g. FileNotFoundError) when the file cannot be read.
    """
    if model is None or str(model).upper() not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}' (choose from {', '.join(SUPPORTED_MODELS)})"
        )

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if "#" in line:
                line = line.split("#", 1)[0].strip()
            if not line:
                continue
            tokens = line.replace(",", " ").split()
            try:
                values = [float(t) for t in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric value in '{line}'")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")
    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")
    return A
