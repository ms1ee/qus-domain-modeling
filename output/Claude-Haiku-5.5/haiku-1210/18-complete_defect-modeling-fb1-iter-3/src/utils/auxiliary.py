"""Auxiliary computations: formatted matrix output and rank calculation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 0:
        A = A.reshape(1, 1)
    elif A.ndim == 1:
        A = A.reshape(-1, 1)
    for row in A:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < 5e-13:
                v = 0.0
            cells.append(f"{v:12.6f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    return int(np.linalg.matrix_rank(A))
