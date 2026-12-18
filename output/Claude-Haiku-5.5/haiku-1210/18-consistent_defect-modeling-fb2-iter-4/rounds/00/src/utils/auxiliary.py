"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DEFAULT_PRECISION = 6


def format_array(A, precision=DEFAULT_PRECISION):
    """Return the values of A as a string with a consistent number of decimals."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    lines = []
    for row in A:
        lines.append(" ".join("{:.{p}f}".format(float(v), p=precision) for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
