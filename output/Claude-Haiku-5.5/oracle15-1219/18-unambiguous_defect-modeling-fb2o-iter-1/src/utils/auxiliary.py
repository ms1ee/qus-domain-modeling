"""Auxiliary helpers: matrix formatting and rank computation."""

import numpy as np

DEFAULT_PRECISION = 4


def format_array(A, precision=DEFAULT_PRECISION):
    """Return the values of A as a formatted multi-line string."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = precision + 6
    lines = []
    for row in A:
        lines.append("  ".join(f"{float(v):{width}.{precision}f}" for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout, with fixed decimal precision."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
