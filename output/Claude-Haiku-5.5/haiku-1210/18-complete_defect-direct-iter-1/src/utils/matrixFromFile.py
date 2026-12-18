"""Reading matrix data from TXT files and managing default data paths."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

# <project src directory>/data
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(SRC_DIR, "data")


def default_data_path(model):
    """Return the default data file path for the given algorithm model."""
    if model not in VALID_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}."
        )
    return os.path.join(DEFAULT_DATA_DIR, f"{model.lower()}.txt")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain comment lines starting with '#' (or trailing
    comments after '#') and blank lines. Values may be separated by
    whitespace or commas.

    Returns a numpy float array. Raises FileNotFoundError, OSError or
    ValueError with a descriptive message on failure.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"Unknown model '{model}'. Valid models: {', '.join(VALID_MODELS)}."
        )
    if not path:
        raise ValueError("No input file path was given.")

    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a data file.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Input file not found: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError:
        raise PermissionError(f"Permission denied when reading '{path}'.")
    except UnicodeDecodeError:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.")
    except OSError as e:
        raise OSError(f"Could not read '{path}': {e}")

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in re.split(r"[,\s]+", content) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(
                f"Non-numeric value on line {line_no} of '{path}': {raw.strip()!r}"
            )
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent row length on line {line_no} of '{path}': "
                f"expected {width} values, found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"File '{path}' contains no matrix data.")

    A = np.array(rows, dtype=float)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            "QR (Gram-Schmidt) requires a matrix with rows >= columns "
            f"(file has {A.shape[0]} x {A.shape[1]})."
        )
    return A
