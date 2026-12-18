"""Reading matrix data from text files and default data path management."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_DIR = "data"
DEFAULT_DATA_FILENAME = "matrix.txt"


def get_default_data_path():
    """Return the default location of the matrix data file."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILENAME)


_SPLIT_PATTERN = re.compile(r"[\s,]+")


def load_array(path, model):
    """Load a matrix from a text file.

    The file may contain space-separated (and, tolerantly, comma-separated)
    numeric values, one matrix row per line. Lines beginning with '#' and
    blank lines are ignored.

    model: "LU", "QR", "HR", "GR" or "URV". Used to validate the shape:
      - LU requires a square matrix.
      - QR, HR and GR require rows >= columns.
      - URV accepts any non-empty shape.

    Returns a numpy float array.
    """
    model_name = str(model).upper() if model is not None else ""
    if model_name not in VALID_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}."
        )

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Matrix data file not found: '{path}'.") from exc
    except IsADirectoryError as exc:
        raise OSError(f"Matrix data path is a directory, not a file: '{path}'.") from exc
    except PermissionError as exc:
        raise OSError(f"Permission denied when reading matrix data file: '{path}'.") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"Matrix data file is not a valid text file: '{path}'.") from exc
    except OSError as exc:
        raise OSError(f"Cannot read matrix data file '{path}': {exc.strerror or exc}.") from exc

    rows = []
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(stripped) if t]
        row = []
        for token in tokens:
            try:
                row.append(float(token))
            except ValueError as exc:
                raise ValueError(
                    f"Invalid numeric value '{token}' at line {lineno} of '{path}'."
                ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"Matrix data file '{path}' contains no matrix data.")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in '{path}': row 1 has {width} values, "
                f"but row {idx} has {len(row)} values."
            )

    A = np.array(rows, dtype=float)
    m, n = A.shape

    if model_name == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, but the data is {m}x{n}.")
    if model_name in ("QR", "HR", "GR") and m < n:
        raise ValueError(
            f"{model_name} decomposition requires rows >= columns, but the data is {m}x{n}."
        )

    return A
