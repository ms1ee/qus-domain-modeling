"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np

DECIMAL_PLACES = 4


def print_array(A):
    """Print only the values of matrix A to stdout with fixed precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    fmt = f"{{:.{DECIMAL_PLACES}f}}"
    for row in A:
        print("  ".join(fmt.format(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A computed at full precision."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
