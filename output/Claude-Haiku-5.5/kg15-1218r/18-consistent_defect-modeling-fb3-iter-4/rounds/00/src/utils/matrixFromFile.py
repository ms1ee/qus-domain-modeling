"""Load matrices from TXT files."""

import numpy as np

COMMENT_PREFIX = "#"

# Shape requirements per algorithm.
_SQUARE_MODELS = {"LU"}
_TALL_MODELS = {"QR", "HR", "GR"}
_ANY_SHAPE_MODELS = {"URV"}
_SUPPORTED_MODELS = _SQUARE_MODELS | _TALL_MODELS | _ANY_SHAPE_MODELS


def load_array(path, model):
    """Load a matrix from a text file.

    Format:
      - values are separated by spaces (commas are also accepted)
      - lines starting with '#' are comments and are ignored
      - blank lines are ignored

    model: "LU", "QR", "HR", "GR" or "URV". Used to validate the matrix shape:
      LU requires a square matrix; QR, HR and GR require rows >= columns;
      URV accepts any non-empty matrix.

    Returns a 2-D numpy float array.
    Raises ValueError for malformed content or unsupported shapes.
    Raises OSError subclasses (e.g. FileNotFoundError) if the file cannot be read.
    """
    model_key = str(model).upper()
    if model_key not in _SUPPORTED_MODELS:
        raise ValueError(f"unsupported model '{model}'")

    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(COMMENT_PREFIX):
                continue
            tokens = stripped.replace(",", " ").split()
            try:
                row = [float(token) for token in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric value in matrix data")
            if not all(np.isfinite(row)):
                raise ValueError(f"line {lineno}: matrix values must be finite")
            rows.append(row)

    if not rows:
        raise ValueError("the file contains no matrix data")

    width = len(rows[0])
    for index, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(
                f"inconsistent row length: row {index} has {len(row)} values, expected {width}"
            )

    A = np.array(rows, dtype=float)
    rows_count, cols_count = A.shape

    if model_key in _SQUARE_MODELS and rows_count != cols_count:
        raise ValueError(
            f"model {model_key} requires a square matrix, got {rows_count}x{cols_count}"
        )
    if model_key in _TALL_MODELS and rows_count < cols_count:
        raise ValueError(
            f"model {model_key} requires rows >= columns, got {rows_count}x{cols_count}"
        )

    return A
