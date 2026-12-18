"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A, one row per line, with fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for x in row:
            value = round(float(x), 4)
            if value == 0.0:
                value = 0.0  # normalise -0.0
            cells.append(f"{value:10.4f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
