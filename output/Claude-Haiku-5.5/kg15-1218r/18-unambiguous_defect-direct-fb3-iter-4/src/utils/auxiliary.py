"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A, formatted with fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = _PRECISION + 6
    for row in A:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < 0.5 * 10 ** (-_PRECISION):
                value = 0.0  # avoid printing "-0.0000"
            cells.append(f"{value:{width}.{_PRECISION}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
