"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.size == 0:
        print()
        return
    for row in A:
        cells = []
        for value in row:
            v = float(value) + 0.0  # normalise negative zero
            cells.append(f"{v:>{PRECISION + 8}.{PRECISION}f}")
        print("".join(cells))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
