"""Auxiliary helpers: formatted matrix output and rank computation."""

import numpy as np

DEFAULT_PRECISION = 6


def format_array(A, precision=DEFAULT_PRECISION):
    """Return the values of A as a formatted string, one matrix row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    lines = []
    for row in A:
        lines.append("  ".join(f"{value: .{precision}f}" for value in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
