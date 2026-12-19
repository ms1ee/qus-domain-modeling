"""Auxiliary computations: matrix output formatting and rank calculation."""
import numpy as np


DECIMAL_PRECISION = 4


def _format_value(value, precision):
    if abs(value) < 0.5 * 10 ** (-precision):
        value = 0.0
    return f"{value:.{precision}f}"


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(f"{_format_value(float(v), DECIMAL_PRECISION):>12}" for v in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
