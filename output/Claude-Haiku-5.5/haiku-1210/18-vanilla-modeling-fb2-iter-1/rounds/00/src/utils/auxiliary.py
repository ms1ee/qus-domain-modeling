"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4
RANK_TOLERANCE = None  # None lets numpy choose the default tolerance


def _format_value(value):
    text = f"{value:.{DECIMAL_PRECISION}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def print_array(A):
    """Print only the values of matrix A, with consistent decimal precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.size == 0:
        print("(empty matrix)")
        return
    rows = []
    for row in A:
        rows.append("  ".join(_format_value(v) for v in row))
    print("\n".join(rows))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(1, -1)
    return int(np.linalg.matrix_rank(A, tol=RANK_TOLERANCE))
