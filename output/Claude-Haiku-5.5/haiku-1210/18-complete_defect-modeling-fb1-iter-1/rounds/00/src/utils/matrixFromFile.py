"""Reading matrix data from TXT files."""

import numpy as np


ENCODING = "utf-8"
SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    The file may start with '#' comment lines (or contain inline '#' comments)
    and may contain blank lines. Values are separated by whitespace or commas.

    model: "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.

    Returns a numpy float ndarray of shape (rows, columns).
    Raises FileNotFoundError / OSError for file problems and ValueError for
    invalid model or malformed content.
    """
    model_code = str(model).upper()
    if model_code not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )

    rows = []
    expected_cols = None
    with open(path, "r", encoding=ENCODING) as fh:
        for line_no, raw in enumerate(fh, start=1):
            content = raw.split("#", 1)[0].replace(",", " ").strip()
            if not content:
                continue
            tokens = content.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"non-numeric value on line {line_no}: '{raw.strip()}'")
            if not all(np.isfinite(values)):
                raise ValueError(f"non-finite value on line {line_no}")
            if expected_cols is None:
                expected_cols = len(values)
            elif len(values) != expected_cols:
                raise ValueError(
                    f"inconsistent column count on line {line_no}: "
                    f"expected {expected_cols}, got {len(values)}"
                )
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)
    if model_code == "LU" and A.shape[0] != A.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {A.shape[0]} x {A.shape[1]}"
        )
    return A
