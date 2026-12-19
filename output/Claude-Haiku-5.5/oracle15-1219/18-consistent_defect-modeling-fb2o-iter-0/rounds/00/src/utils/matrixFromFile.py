"""Loading matrices from text files.

Input files are TXT files whose entries are separated by spaces (commas are
also tolerated). Lines starting with '#' are comments and blank lines are ignored.
"""

import os
import re

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")
_SPLIT_PATTERN = re.compile(r"[\s,]+")


def load_array(path, model):
    """Load a matrix from a text file and validate it for the given model.

    Parameters
    ----------
    path : str
        Path to the matrix data file.
    model : str
        One of "LU", "QR", "HR", "GR" or "URV".

    Returns
    -------
    numpy.ndarray
        2-D float array.

    Raises
    ------
    ValueError
        If the model is unknown, the file content is malformed, or the matrix
        does not satisfy the requirements of the chosen model.
    OSError
        If the file cannot be read (missing, directory, permissions, ...).
    """
    model_key = str(model).upper() if model is not None else ""
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}."
        )

    if not os.path.exists(path):
        raise FileNotFoundError(f"Matrix data file not found: '{path}'.")
    if os.path.isdir(path):
        raise IsADirectoryError(f"Expected a file but got a directory: '{path}'.")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except PermissionError as exc:
        raise PermissionError(f"Permission denied reading '{path}'.") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"File '{path}' is not a valid UTF-8 text file.") from exc

    rows = []
    width = None
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = [t for t in _SPLIT_PATTERN.split(stripped) if t]
        try:
            values = [float(t) for t in tokens]
        except ValueError as exc:
            raise ValueError(
                f"Invalid numeric value on line {line_no} of '{path}': {stripped!r}."
            ) from exc
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"Inconsistent row length on line {line_no} of '{path}': "
                f"expected {width} values, found {len(values)}."
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError(f"Matrix in '{path}' contains non-finite values.")

    m, n = A.shape
    if model_key == "QR" and m < n:
        raise ValueError(
            f"QR (Gram-Schmidt) requires a matrix with rows >= columns; got {m}x{n}."
        )
    return A
