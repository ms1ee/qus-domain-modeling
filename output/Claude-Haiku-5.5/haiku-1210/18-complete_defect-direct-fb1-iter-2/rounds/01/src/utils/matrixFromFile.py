import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

PROJECT_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(PROJECT_SRC_DIR, "data")


def default_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).lower()}_matrix.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines beginning with '#' are comments, blank lines are ignored, and values
    may be separated by whitespace or commas. If path is None, the default data
    path for the model is used.

    Returns a numpy float array.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"invalid model '{model}'; choose one of: " + ", ".join(SUPPORTED_MODELS)
        )

    if path is None:
        path = default_path(model_key)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but got a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: file is not valid UTF-8 text ({exc})") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        tokens = line.replace(",", " ").split()
        if not tokens:
            continue
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(
                f"{path}: line {lineno}: non-numeric value in matrix data"
            ) from None
        if rows and len(values) != len(rows[0]):
            raise ValueError(
                f"{path}: line {lineno}: expected {len(rows[0])} values per row, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no matrix data found in file")

    return np.array(rows, dtype=float)
