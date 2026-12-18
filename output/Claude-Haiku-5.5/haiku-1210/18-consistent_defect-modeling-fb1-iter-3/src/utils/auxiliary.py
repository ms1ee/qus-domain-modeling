"""Auxiliary computations: formatted printing and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(value, precision=DECIMAL_PRECISION):
    threshold = 0.5 * 10 ** (-precision)
    if abs(value) < threshold:
        value = 0.0
    return f"{value:.{precision}f}"


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    matrix = np.asarray(A, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(1, -1)
    for row in matrix:
        print("  ".join(f"{_format_value(float(v)):>{DECIMAL_PRECISION + 6}}" for v in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    matrix = np.asarray(A, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(1, -1)
    for row in matrix:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A computed from its singular values."""
    matrix = np.asarray(A, dtype=float)
    if matrix.size == 0:
        return 0
    singular_values = np.linalg.svd(matrix, compute_uv=False)
    tol = singular_values.max() * max(matrix.shape) * np.finfo(float).eps
    return int(np.sum(singular_values > tol))
