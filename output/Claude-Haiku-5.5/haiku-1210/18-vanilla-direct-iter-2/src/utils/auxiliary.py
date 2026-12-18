"""Auxiliary matrix helpers: formatted output and rank computation."""

import numpy as np


PRECISION = 4


def _format_value(x):
    text = f"{x:.{PRECISION}f}"
    # Avoid printing negative zero
    if float(text) == 0.0:
        text = f"{0.0:.{PRECISION}f}"
    return text


def print_array(A):
    """Print only the values of matrix A, with consistent decimal precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.size == 0:
        print("(empty)")
        return
    cells = [[_format_value(float(v)) for v in row] for row in arr]
    col_width = max(len(c) for row in cells for c in row)
    for row in cells:
        print("  ".join(c.rjust(col_width) for c in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
