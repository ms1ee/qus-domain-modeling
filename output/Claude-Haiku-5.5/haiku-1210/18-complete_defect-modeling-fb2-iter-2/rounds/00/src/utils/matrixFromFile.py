"""Loading matrix data from TXT files."""

import os

import numpy as np

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DATA_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "data", "matrix.txt"
)


def _parse_matrix_text(text, source):
    rows = []
    width = None
    for line_no, raw in enumerate(text.splitlines(), start=1):
        content = raw.split("#", 1)[0].strip()
        if not content:
            continue
        tokens = [t for t in content.replace(",", " ").split() if t]
        values = []
        for tok in tokens:
            try:
                value = float(tok)
            except ValueError:
                raise ValueError(
                    f"{source}, line {line_no}: invalid numeric value '{tok}'"
                )
            if not np.isfinite(value):
                raise ValueError(
                    f"{source}, line {line_no}: non-finite value '{tok}'"
                )
            values.append(value)
        if width is None:
            width = len(values)
        elif len(values) != width:
            raise ValueError(
                f"{source}, line {line_no}: expected {width} values per row, "
                f"found {len(values)}"
            )
        rows.append(values)

    if not rows:
        raise ValueError(f"{source}: no matrix data found")
    return np.array(rows, dtype=float)


def load_array(path, model):
    """Load a matrix from a TXT file.

    model: one of "LU", "QR", "HR", "GR" or "URV". LU requires a square matrix.
    Lines starting with '#' (or text after '#') are comments; blank lines are
    ignored. Values may be separated by whitespace or commas.
    Raises OSError for file access problems and ValueError for invalid content.
    """
    if model not in SUPPORTED_MODELS:
        raise ValueError(
            f"unsupported model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}"
        )
    if path is None:
        raise ValueError("no input file path given")

    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()

    matrix = _parse_matrix_text(text, path)
    if model == "LU" and matrix.shape[0] != matrix.shape[1]:
        raise ValueError(
            f"LU decomposition requires a square matrix, but '{path}' is "
            f"{matrix.shape[0]}x{matrix.shape[1]}"
        )
    return matrix
