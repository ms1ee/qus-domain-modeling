"""Load matrices from text data files."""

import os
import re

import numpy as np

from config import SUPPORTED_MODELS


_SPLIT_PATTERN = re.compile(r"[,\s;]+")


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    Lines starting with '#' are comments; blank lines are ignored.
    Values may be separated by commas, semicolons, tabs or spaces.
    Returns a numpy float array.
    Raises FileNotFoundError, IsADirectoryError, PermissionError or ValueError
    with a descriptive message.
    """
    model_code = str(model).upper() if model is not None else ""
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )

    if not path:
        raise ValueError("No input file path was provided.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Input file not found: '{path}'.")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Input path is a directory, not a file: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.")
    except OSError as exc:
        raise OSError(f"Could not read '{path}': {exc}")

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Non-numeric value on line {line_no} of '{path}': '{stripped}'."
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"File '{path}' contains no matrix data.")

    width = len(rows[0])
    for idx, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent row length in '{path}': row 1 has {width} values, "
                f"row {idx + 1} has {len(row)} values."
            )

    A = np.array(rows, dtype=float)

    if model_code == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' is "
            f"{A.shape[0]}x{A.shape[1]}."
        )

    return A
