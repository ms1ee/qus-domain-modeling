"""Reading matrix data from TXT files and managing default data paths."""

import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")


def default_path(model):
    """Return the default data file path for the given model."""
    return os.path.join(DEFAULT_DATA_DIR, f"{model}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    - path: file path; if None, the default path for the model is used.
    - model: one of "LU", "QR", "HR", "GR", "URV".

    The file may contain '#' comment lines (or inline comments) and blank lines.
    Values may be separated by whitespace and/or commas.
    Returns a 2-D numpy float array.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; valid models are: {', '.join(VALID_MODELS)}"
        )

    if path is None:
        path = default_path(model)

    if not os.path.exists(path):
        raise FileNotFoundError(f"matrix data file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"expected a file but found a directory: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError:
        raise PermissionError(f"permission denied when reading: {path}")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not a valid UTF-8 text file: {exc}")

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        values = []
        for tok in tokens:
            try:
                val = float(tok)
            except ValueError:
                raise ValueError(
                    f"{path}, line {lineno}: invalid numeric value '{tok}'"
                )
            if not np.isfinite(val):
                raise ValueError(
                    f"{path}, line {lineno}: non-finite value '{tok}'"
                )
            values.append(val)
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{path}, line {lineno}: expected {width} values per row, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{path} contains no matrix data")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires a matrix with at least as many rows as "
            f"columns; got {A.shape[0]}x{A.shape[1]}"
        )

    return A
