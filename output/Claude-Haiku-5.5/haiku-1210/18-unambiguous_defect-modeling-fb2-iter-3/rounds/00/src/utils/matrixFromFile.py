"""Reading matrix data from text files."""

import os
import re

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DELIMITER_PATTERN = re.compile(r"[,;\s]+")

# Default data storage directory: <project root>/data
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STORAGE_PATH = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_STORAGE_PATH, "matrix.txt")


def default_input_path():
    """Return the default matrix data file path."""
    return DEFAULT_INPUT_FILE


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values may be
    separated by whitespace, commas or semicolons. Each non-empty data line
    is one matrix row.

    model: one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float ndarray.
    Raises ValueError for invalid model names or malformed data, and OSError
    for file access problems.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"input file not found: {path}")
    if os.path.isdir(path):
        raise IsADirectoryError(f"input path is a directory, not a file: {path}")

    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except PermissionError as exc:
        raise PermissionError(f"permission denied reading file: {path}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"input file is not a valid text file: {path}") from exc

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Ignore trailing inline comments
        if "#" in stripped:
            stripped = stripped.split("#", 1)[0].strip()
            if not stripped:
                continue
        tokens = [t for t in DELIMITER_PATTERN.split(stripped) if t]
        try:
            row = [float(t) for t in tokens]
        except ValueError as exc:
            raise ValueError(
                f"non-numeric value on line {line_no} of {path}"
            ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"no matrix data found in file: {path}")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length in {path}: data row {idx} has "
                f"{len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"matrix contains non-finite values: {path}")
    return A
