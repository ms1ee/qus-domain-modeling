"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np

DECIMAL_PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    width = DECIMAL_PRECISION + 6
    for row in A:
        print("  ".join(f"{float(v):{width}.{DECIMAL_PRECISION}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
