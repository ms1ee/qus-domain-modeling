"""Matrix data management: loading matrices from text files.

Input files are plain text. Values may be separated by whitespace or commas.
Lines beginning with '#' are comments and blank lines are ignored.
"""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_STORAGE_DIR = "data"
DEFAULT_INPUT_FILE = "matrix.txt"


def get_default_input_path():
    """Return the default storage path for matrix data files."""
    return os.path.join(DEFAULT_STORAGE_DIR, DEFAULT_INPUT_FILE)


def load_array(path, model):
    """Load a matrix from a text file and return it as a numpy float array.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Raises ValueError for an unsupported model or malformed data, and
    FileNotFoundError / OSError for file access problems.
    """
    model_key = str(model).upper()
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose one of {', '.join(SUPPORTED_MODELS)}"
        )

    if path is None:
        path = get_default_input_path()

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: '{path}'")
    if os.path.isdir(path):
        raise ValueError(f"'{path}' is a directory, not a data file")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError:
        raise ValueError(f"'{path}' is not a valid UTF-8 text file")
    except OSError as exc:
        reason = exc.strerror or str(exc)
        raise OSError(f"cannot read '{path}': {reason}") from exc

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [tok for tok in re.split(r"[,\s]+", content) if tok]
        try:
            row = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno} of '{path}' contains a non-numeric value")
        if not all(np.isfinite(row)):
            raise ValueError(f"line {lineno} of '{path}' contains a non-finite value")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                f"line {lineno} of '{path}' has {len(row)} values, expected {width}"
            )
        rows.append(row)

    if not rows:
        raise ValueError(f"'{path}' contains no matrix data")

    return np.array(rows, dtype=float)
