"""Auxiliary matrix utilities: formatted output and rank."""

import numpy as np

_DECIMALS = 4


def _format_value(v):
    v = float(v)
    if abs(v) < 0.5 * 10 ** (-_DECIMALS):
        v = 0.0  # avoid printing "-0.0000"
    return f"{v:.{_DECIMALS}f}"


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    cells = [[_format_value(v) for v in row] for row in A]
    width = max((len(c) for row in cells for c in row), default=1)
    for row in cells:
        print("  ".join(c.rjust(width) for c in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
