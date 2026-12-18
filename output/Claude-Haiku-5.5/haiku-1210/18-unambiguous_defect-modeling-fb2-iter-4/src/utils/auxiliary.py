"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DEFAULT_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout, with fixed decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    precision = DEFAULT_PRECISION
    threshold = 0.5 * 10 ** (-precision)
    width = precision + 8
    for row in arr:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < threshold:
                v = 0.0
            cells.append(f"{v:>{width}.{precision}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
