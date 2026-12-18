"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < 5e-13:
                value = 0.0
            cells.append(f"{value: .6f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
