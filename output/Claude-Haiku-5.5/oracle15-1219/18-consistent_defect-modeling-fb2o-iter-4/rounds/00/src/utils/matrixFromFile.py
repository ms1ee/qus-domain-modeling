"""Reading matrix data from text files.

Files may contain '#' comment lines and blank lines. Values may be separated
by whitespace (the primary TXT format) or by commas (the default storage
format); both are accepted.
"""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a text file for the given decomposition model.

    model must be one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array. Raises OSError for file access problems and
    ValueError for malformed content or shape requirements of the model.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of "
            + ", ".join(SUPPORTED_MODELS)
        )

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    rows = []
    width = None
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.replace(",", " ").split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            bad = next(tok for tok in tokens if not _is_float(tok))
            raise ValueError(
                f"line {lineno}: non-numeric value '{bad}'"
            ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)

    if model_name == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]}x{A.shape[1]}"
        )
    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]}x{A.shape[1]}"
        )

    return A


def _is_float(token):
    try:
        float(token)
        return True
    except ValueError:
        return False
