"""Auxiliary computations: formatted output and matrix rank."""

import sys

import numpy as np

_DISPLAY_PRECISION = 4
_ZERO_EPS = 0.5 * 10 ** (-_DISPLAY_PRECISION)


def print_array(A):
    """Print only the values of matrix A to stdout, formatted with 4 decimals."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        cells = []
        for v in row:
            v = float(v)
            if abs(v) < _ZERO_EPS:
                v = 0.0  # avoid printing "-0.0000"
            cells.append(f"{v:>12.{_DISPLAY_PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.ndim != 2:
        raise ValueError("rank_of_matrix requires a 2-D matrix")
    return int(np.linalg.matrix_rank(A))
