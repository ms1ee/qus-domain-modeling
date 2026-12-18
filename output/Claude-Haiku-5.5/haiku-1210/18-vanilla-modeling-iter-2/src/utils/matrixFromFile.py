"""Load matrix data from TXT files (space-separated values)."""
import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Read a matrix from a TXT file.

    The file may contain '#' comment lines and blank lines. Values are
    whitespace-separated. The shape is validated against the requirements
    of the chosen model:
      - LU: square matrix
      - QR: rows >= columns
      - HR, GR, URV: any non-empty matrix
    Returns a numpy float array.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")

    rows = []
    width = None
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.split()
            try:
                values = [float(tok) for tok in tokens]
            except ValueError:
                raise ValueError(f"line {lineno}: non-numeric entry in '{line}'") from None
            if not all(np.isfinite(values)):
                raise ValueError(f"line {lineno}: entries must be finite numbers")
            if width is None:
                width = len(values)
            elif len(values) != width:
                raise ValueError(
                    f"line {lineno}: expected {width} values but found {len(values)}")
            rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)
    m, n = A.shape
    if model_name == "LU" and m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}")
    if model_name == "QR" and m < n:
        raise ValueError(f"QR decomposition requires rows >= columns, got {m}x{n}")
    return A
