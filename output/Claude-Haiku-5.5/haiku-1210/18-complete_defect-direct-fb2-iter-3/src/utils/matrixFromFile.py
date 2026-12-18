"""Loading matrix data from TXT files and managing default data paths."""

import os

import numpy as np


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def default_data_path(model):
    """Return the default data file path for the given algorithm name."""
    return os.path.join(DEFAULT_DATA_DIR, f"{str(model).upper()}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: one of "LU", "QR", "HR", "GR", "URV" (case-insensitive).
    If path is None, the default data file for the model is used.

    File format: whitespace- and/or comma-separated numbers, one matrix row
    per line. Lines beginning with '#' (after optional whitespace) are
    comments, text after an inline '#' is ignored, and blank lines are skipped.

    Returns a 2-D numpy float array.
    Raises ValueError for invalid model or malformed content, and OSError
    subclasses (e.g. FileNotFoundError) for file access problems.
    """
    model_key = str(model).upper()
    if model_key not in VALID_MODELS:
        raise ValueError(
            f"unsupported algorithm '{model}'; choose from {', '.join(VALID_MODELS)}"
        )

    if path is None:
        path = default_data_path(model_key)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but found a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}")
    except UnicodeDecodeError:
        raise ValueError(f"{path}: file is not valid UTF-8 text")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue

        tokens = line.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"{path}, line {lineno}: non-numeric entry in matrix data")

        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"{path}, line {lineno}: expected {width} values per row, found {len(row)}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"{path}: no matrix data found")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"{path}: matrix contains non-finite values")
    return A
