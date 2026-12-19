"""Auxiliary functions: matrix printing and rank computation."""

import numpy as np

DISPLAY_DECIMALS = 4


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        line = "  ".join(f"{v:.{DISPLAY_DECIMALS}f}" for v in row)
        print(line.replace("-0." + "0" * DISPLAY_DECIMALS, "0." + "0" * DISPLAY_DECIMALS))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
