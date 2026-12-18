"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


PRECISION = 4


def print_array(A):
    """Print only the values of matrix A, one row per line, to stdout."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    threshold = 0.5 * 10 ** (-PRECISION)
    for row in A:
        cells = []
        for value in row:
            v = 0.0 if abs(value) < threshold else float(value)
            cells.append(f"{v:12.{PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
