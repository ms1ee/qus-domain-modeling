"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def format_array(A, precision=DECIMAL_PRECISION):
    """Return a string with the values of A, one row per line."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    threshold = 0.5 * 10 ** (-precision)
    M = np.where(np.abs(M) < threshold, 0.0, M)
    cells = [[f"{v:.{precision}f}" for v in row] for row in M]
    width = max((len(c) for row in cells for c in row), default=0)
    lines = ["  ".join(c.rjust(width) for c in row) for row in cells]
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout with fixed decimal precision."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
