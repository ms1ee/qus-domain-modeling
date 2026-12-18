"""Read matrices from whitespace-separated TXT files."""

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    - Lines beginning with '#' (after optional whitespace) are comments.
    - Blank lines are ignored.
    - Values are separated by spaces (any whitespace).

    model must be one of "LU", "QR", "HR", "GR", "URV".
    Returns a numpy float array of shape (rows, cols).
    Raises ValueError for invalid model or malformed content,
    FileNotFoundError / OSError for file access problems.
    """
    if model not in VALID_MODELS:
        raise ValueError(
            f"Unsupported model '{model}'. Valid options: {', '.join(VALID_MODELS)}."
        )

    rows = []
    expected_cols = None
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(
                    f"Invalid numeric value on line {lineno} of '{path}'."
                ) from None
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"Inconsistent column count on line {lineno} of '{path}': "
                    f"expected {expected_cols}, got {len(values)}."
                )
            rows.append(values)

    if not rows:
        raise ValueError(f"No matrix data found in '{path}'.")

    return np.array(rows, dtype=float)
