"""Auxiliary helpers: formatted output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 6
_ZERO_THRESHOLD = 5e-13


def _format_value(value):
    if abs(value) < _ZERO_THRESHOLD:
        value = 0.0
    return f"{value:.{DECIMAL_PRECISION}f}"


def format_matrix(A):
    """Return the matrix values as a formatted multi-line string."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    lines = []
    for row in arr:
        lines.append("  ".join(f"{_format_value(float(v)):>{DECIMAL_PRECISION + 8}}" for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout with fixed decimal precision."""
    print(format_matrix(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    return int(np.linalg.matrix_rank(np.asarray(A, dtype=float)))
