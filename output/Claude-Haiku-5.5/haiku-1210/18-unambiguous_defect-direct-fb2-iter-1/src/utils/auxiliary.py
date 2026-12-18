"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMALS = 4


def print_array(A):
    """Print only the values of A to stdout, one row per line, with fixed precision."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        print("  ".join("{:>12.{d}f}".format(float(x), d=DECIMALS) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    return int(np.linalg.matrix_rank(M))
