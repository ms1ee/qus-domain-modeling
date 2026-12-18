"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DEFAULT_DECIMAL_PRECISION = 4


def format_array(A, precision=DEFAULT_DECIMAL_PRECISION):
    """Return a string with the values of A using a fixed number of decimals."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = "{:." + str(int(precision)) + "f}"
    lines = []
    for row in M:
        lines.append("  ".join(fmt.format(float(v) + 0.0) for v in row))
    return "\n".join(lines)


def format_array_full(A):
    """Return a string with the values of A at full floating-point precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    lines = []
    for row in M:
        lines.append("  ".join(repr(float(v)) for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout (consistent decimal precision)."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A as an integer."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
