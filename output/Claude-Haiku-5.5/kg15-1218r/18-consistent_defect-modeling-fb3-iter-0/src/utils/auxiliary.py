"""Auxiliary computations: formatted printing and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 6
RANK_TOLERANCE = None  # None lets numpy choose the default SVD-based tolerance


def print_array(A):
    """Print only the values of ``A`` to stdout with consistent decimal precision."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = f"{{:.{DECIMAL_PRECISION}f}}"
    for row in matrix:
        print("  ".join(fmt.format(value + 0.0) for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix ``A``."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    if matrix.size == 0:
        return 0
    return int(np.linalg.matrix_rank(matrix, tol=RANK_TOLERANCE))
