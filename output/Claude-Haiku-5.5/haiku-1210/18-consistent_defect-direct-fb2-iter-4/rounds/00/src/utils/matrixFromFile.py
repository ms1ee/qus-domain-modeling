import os

import numpy as np

VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)


def _check_model(model):
    if model not in VALID_MODELS:
        raise ValueError(
            f"unknown model '{model}'; expected one of {', '.join(VALID_MODELS)}"
        )


def default_data_path(model):
    """Return the default data file path for the given algorithm."""
    _check_model(model)
    return os.path.join(DATA_DIR, f"{model.lower()}_matrix.csv")


def parse_matrix_lines(lines):
    """
    Parse matrix rows from text lines.

    Values may be separated by whitespace or commas. Lines starting with '#'
    (after stripping) and blank lines are ignored.
    """
    rows = []
    for lineno, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.replace(",", " ").split()
        try:
            row = [float(t) for t in tokens]
        except ValueError:
            raise ValueError(f"line {lineno}: non-numeric value in '{line}'")
        if rows and len(row) != len(rows[0]):
            raise ValueError(
                f"line {lineno}: expected {len(rows[0])} values, found {len(row)}"
            )
        rows.append(row)
    if not rows:
        raise ValueError("no matrix data found")
    return np.array(rows, dtype=float)


def load_array(path, model):
    """
    Load a matrix from a text file.

    path: file path; if None, the default data file for `model` is used.
    model: "LU", "QR", "HR", "GR" or "URV".
    Raises OSError on file problems and ValueError on invalid data.
    """
    _check_model(model)
    if path is None:
        path = default_data_path(model)

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    A = parse_matrix_lines(lines)

    if model == "QR" and A.shape[0] < A.shape[1]:
        raise ValueError("QR (Gram-Schmidt) requires rows >= columns")
    return A
