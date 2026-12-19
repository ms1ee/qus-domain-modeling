"""Load matrix data from TXT files."""

import os

import numpy as np

from utils.config import SUPPORTED_MODELS


def load_array(path, model):
    """Read a matrix from a TXT file.

    The file may contain '#' comment lines (or trailing comments) and blank
    lines. Values may be separated by whitespace and/or commas.

    model: one of "LU", "QR", "HR", "GR", "URV".
    Returns a 2-D numpy float array.

    Raises OSError for file access problems and ValueError for invalid data.
    """
    model_name = str(model).upper()
    if model_name not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; supported models: "
            + ", ".join(SUPPORTED_MODELS)
        )

    if os.path.isdir(path):
        raise OSError(f"'{path}' is a directory, not a matrix file")

    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    rows = []
    width = None
    for lineno, raw in enumerate(lines, start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = content.replace(",", " ").split()
        values = []
        for tok in tokens:
            try:
                values.append(float(tok))
            except ValueError:
                raise ValueError(
                    f"line {lineno}: non-numeric value '{tok}'"
                ) from None
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"line {lineno}: expected {width} values per row, found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError("file contains no matrix data")

    A = np.array(rows, dtype=float)
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")

    if model_name == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError(
            f"QR (Gram-Schmidt) requires rows >= columns, got {A.shape[0]} x {A.shape[1]}"
        )

    return A
