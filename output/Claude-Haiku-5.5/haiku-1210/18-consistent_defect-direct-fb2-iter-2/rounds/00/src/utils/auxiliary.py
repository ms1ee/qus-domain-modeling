"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


_FIELD_WIDTH = 12
_DECIMALS = 4


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("".join(f"{(float(x) + 0.0):{_FIELD_WIDTH}.{_DECIMALS}f}" for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
