"""Auxiliary matrix utilities: output formatting and rank computation."""

import numpy as np


def print_array(A):
    """Print the values of matrix A to stdout, one row per line.

    Every value is printed with full floating-point precision (shortest
    round-trip representation), so the output is consistent and lossless.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(repr(float(x)) for x in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
