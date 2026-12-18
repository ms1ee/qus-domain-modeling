"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DEFAULT_DECIMAL_PRECISION = 4


def format_array(A, precision=DEFAULT_DECIMAL_PRECISION):
    """Return a string with the values of A formatted to `precision` decimals."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    threshold = 0.5 * 10 ** (-precision)
    width = precision + 4
    lines = []
    for row in M:
        cells = []
        for value in row:
            v = 0.0 if abs(value) < threshold else float(value)
            cells.append(f"{v:{width}.{precision}f}")
        lines.append(" ".join(cells))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
