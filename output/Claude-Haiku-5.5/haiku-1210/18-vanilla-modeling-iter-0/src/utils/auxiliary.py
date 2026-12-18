"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(value):
    text = f"{value:.{DECIMAL_PRECISION}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(_format_value(v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an integer."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
