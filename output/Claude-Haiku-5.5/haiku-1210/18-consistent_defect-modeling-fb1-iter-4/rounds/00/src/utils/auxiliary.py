"""Auxiliary computations: formatted output and rank."""

import numpy as np

DECIMAL_PRECISION = 6


def _format_value(value: float) -> str:
    if abs(value) < 0.5 * 10 ** (-DECIMAL_PRECISION):
        value = 0.0
    return f"{value:.{DECIMAL_PRECISION}f}"


def print_array(A):
    """Print only the values of A with consistent decimal precision."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    for row in matrix:
        print("  ".join(f"{_format_value(float(v)):>12}" for v in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    if matrix.size == 0:
        return 0
    return int(np.linalg.matrix_rank(matrix))
