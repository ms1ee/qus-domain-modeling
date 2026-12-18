"""Auxiliary helpers: formatted output and matrix rank."""

import numpy as np


def _format_value(value, precision):
    text = f"{value:.{precision}f}"
    if float(text) == 0.0:
        text = f"{0.0:.{precision}f}"
    return text


def print_array(A, precision=4):
    """Print only the values of matrix A with consistent decimal precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    cells = [[_format_value(v, precision) for v in row] for row in M]
    width = max((len(c) for row in cells for c in row), default=1)
    for row in cells:
        print("  ".join(c.rjust(width) for c in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
