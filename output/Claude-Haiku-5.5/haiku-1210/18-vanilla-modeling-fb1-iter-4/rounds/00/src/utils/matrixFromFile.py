"""Load matrix data from space-separated TXT files."""

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


def load_array(path, model):
    """Load a matrix from a TXT file.

    Lines that are blank or start with '#' are ignored. Values are separated
    by whitespace. `model` is one of "LU", "QR", "HR", "GR" or "URV".
    Returns a numpy float array of shape (rows, columns).
    Raises FileNotFoundError, OSError, or ValueError with a clear message.
    """
    model_key = str(model).strip().upper() if model is not None else ""
    if model_key not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; choose one of {', '.join(SUPPORTED_MODELS)}"
        )

    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.readlines()

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = stripped.split()
        try:
            values = [float(tok) for tok in tokens]
        except ValueError:
            raise ValueError(f"line {lineno} contains a non-numeric value")
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno} has {len(values)} values, expected {width}"
            )
        rows.append(values)

    if not rows:
        raise ValueError("no matrix data found in file")

    A = np.array(rows, dtype=float)
    if model_key == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires a matrix with rows >= columns")
    return A
