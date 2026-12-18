"""Auxiliary helpers: formatted output and rank computation."""
import numpy as np


DECIMAL_PRECISION = 4
_ZERO_THRESHOLD = 0.5 * 10 ** (-DECIMAL_PRECISION)


def print_array(A):
    """Print only the values of A to stdout, one row per line, with fixed
    decimal precision."""
    matrix = np.asarray(A, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(1, -1)
    for row in matrix:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < _ZERO_THRESHOLD:
                v = 0.0
            cells.append(f"{v:{12}.{DECIMAL_PRECISION}f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of A as an integer."""
    matrix = np.asarray(A, dtype=float)
    if matrix.size == 0:
        return 0
    if matrix.ndim == 1:
        matrix = matrix.reshape(1, -1)
    return int(np.linalg.matrix_rank(matrix))
