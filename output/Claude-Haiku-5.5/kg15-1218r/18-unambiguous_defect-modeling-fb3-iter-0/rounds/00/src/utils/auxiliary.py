"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of A, formatted with fixed decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 8
    for row in arr:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < 0.5 * 10 ** (-DECIMAL_PRECISION):
                value = 0.0
            cells.append(f"{value:{width}.{DECIMAL_PRECISION}f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
