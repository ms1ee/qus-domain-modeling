"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np


DEFAULT_PRECISION = 4


def format_array(A, precision=DEFAULT_PRECISION):
    """Return a formatted string containing only the values of A."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    if M.size == 0:
        return ""
    threshold = 0.5 * 10 ** (-precision)
    width = precision + 8
    lines = []
    for row in M:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < threshold:
                v = 0.0
            cells.append(f"{v:{width}.{precision}f}")
        lines.append(" ".join(cells))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout, with appropriate decimal precision."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    return int(np.linalg.matrix_rank(M))
