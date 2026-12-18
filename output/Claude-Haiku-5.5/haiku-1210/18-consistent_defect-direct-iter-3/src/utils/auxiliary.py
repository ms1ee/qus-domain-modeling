"""Auxiliary computations and formatted output for matrices."""

import numpy as np


PRINT_PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print(" ".join("%.*f" % (PRINT_PRECISION, v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
