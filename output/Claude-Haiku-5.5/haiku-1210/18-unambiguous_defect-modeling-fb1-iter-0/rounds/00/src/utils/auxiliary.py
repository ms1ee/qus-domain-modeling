"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of A to stdout, one row per line, with fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for x in row:
            value = round(float(x), DECIMAL_PRECISION) + 0.0  # avoid printing -0.0000
            cells.append(f"{value:.{DECIMAL_PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
