"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np

DECIMAL_PRECISION = 4
_ZERO_EPS = 5e-12


def print_array(A):
    """Print only the values of matrix A with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 6
    for row in A:
        cells = []
        for x in row:
            x = float(x)
            if abs(x) < _ZERO_EPS:
                x = 0.0
            cells.append(f"{x:{width}.{DECIMAL_PRECISION}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
