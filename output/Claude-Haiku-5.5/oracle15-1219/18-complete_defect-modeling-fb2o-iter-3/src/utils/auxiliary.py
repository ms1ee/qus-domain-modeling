"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DEFAULT_TOLERANCE = None  # None lets numpy choose its default tolerance.


def print_array(A):
    """Print only the values of matrix A to stdout, aligned in columns."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for v in row:
            if v == 0:
                v = 0.0  # normalize -0.0
            cells.append("%12.6f" % v)
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A, tol=DEFAULT_TOLERANCE))
