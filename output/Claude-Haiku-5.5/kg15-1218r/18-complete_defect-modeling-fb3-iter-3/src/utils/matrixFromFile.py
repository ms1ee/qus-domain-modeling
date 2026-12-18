"""Reading matrix data from TXT files and managing the default data path."""

import os

import numpy as np


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Default directory in which matrix data files are searched when a
# relative path does not exist as given.
DEFAULT_DATA_DIR = os.path.join(_PROJECT_ROOT, "data")

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def resolve_path(path):
    """Resolve a matrix file path, falling back to the default data directory."""
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_DATA_DIR, path)
        if os.path.isfile(candidate):
            return candidate
    if os.path.isdir(path):
        raise IsADirectoryError(f"'{path}' is a directory, not a matrix data file.")
    raise FileNotFoundError(
        f"Matrix data file not found: '{path}' "
        f"(also searched in default data directory '{DEFAULT_DATA_DIR}')."
    )


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may contain blank lines and comment lines starting with '#'.
    Values in a row may be separated by whitespace or commas.

    Args:
        path: path of the matrix data file.
        model: algorithm name, one of "LU", "QR", "HR", "GR", "URV".

    Returns:
        numpy.ndarray of float values with shape (rows, columns).

    Raises:
        ValueError: invalid model or malformed matrix data.
        FileNotFoundError / PermissionError / OSError: file access problems.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Choose one of: {', '.join(SUPPORTED_MODELS)}."
        )

    resolved = resolve_path(path)
    try:
        with open(resolved, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"File '{resolved}' is not a valid text file: {exc}") from exc

    rows = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            row = [float(tok) for tok in tokens]
        except ValueError as exc:
            raise ValueError(
                f"Invalid numeric value on line {line_no} of '{resolved}': {stripped!r}"
            ) from exc
        rows.append(row)

    if not rows:
        raise ValueError(f"No matrix data found in '{resolved}'.")

    width = len(rows[0])
    for idx, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"Inconsistent column count in '{resolved}': data row {idx} has "
                f"{len(row)} values, expected {width}."
            )

    matrix = np.array(rows, dtype=float)

    if model == "QR" and matrix.shape[0] < matrix.shape[1]:
        raise ValueError(
            "QR (Gram-Schmidt) decomposition requires a matrix with rows >= columns."
        )
    return matrix
