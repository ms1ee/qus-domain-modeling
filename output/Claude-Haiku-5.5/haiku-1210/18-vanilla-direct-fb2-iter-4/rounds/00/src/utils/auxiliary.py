"""Auxiliary helpers: formatted output and matrix rank."""

import numpy as np

PRINT_PRECISION = 4


def print_array(A):
    """Print the values of matrix A with consistent decimal precision.

    Only the values are printed (no labels or brackets).
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for v in row:
            v = float(v)
            if round(v, PRINT_PRECISION) == 0.0:
                v = 0.0  # avoid printing negative zero
            cells.append(f"{v:12.{PRINT_PRECISION}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("rank requires a 2-D matrix")
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
