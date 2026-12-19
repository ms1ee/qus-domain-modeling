"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PLACES = 6


def print_array(A):
    """Print only the values of matrix A, one row per line, formatted."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    fmt = "{:12.%df}" % DECIMAL_PLACES
    zero_threshold = 0.5 * 10 ** (-DECIMAL_PLACES)
    for row in A:
        cells = []
        for v in row:
            value = 0.0 if abs(v) < zero_threshold else float(v)
            cells.append(fmt.format(value))
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
