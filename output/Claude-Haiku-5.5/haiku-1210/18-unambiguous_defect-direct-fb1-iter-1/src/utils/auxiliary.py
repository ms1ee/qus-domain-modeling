"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A, precision=6):
    """Print only the values of matrix A to stdout, formatted with fixed decimals."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = precision + 6
    fmt = "%%%d.%df" % (width, precision)
    for row in A:
        print("".join(fmt % v if v != 0 else fmt % 0.0 for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
