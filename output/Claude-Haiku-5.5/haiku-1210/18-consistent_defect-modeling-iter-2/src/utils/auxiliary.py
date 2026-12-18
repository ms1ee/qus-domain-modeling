"""Auxiliary computations: matrix printing and rank calculation."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout, one row per line.

    Every value is printed with the same full floating-point representation
    (shortest string that round-trips to the same double).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(repr(float(x)) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
