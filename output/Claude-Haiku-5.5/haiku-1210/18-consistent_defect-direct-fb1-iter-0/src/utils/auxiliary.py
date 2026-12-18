"""Auxiliary matrix output and rank computation."""

import numpy as np


DECIMALS = 4


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(f"{x:.{DECIMALS}f}" for x in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(repr(float(x)) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
