"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np


DEFAULT_PRECISION = 4


def _format_value(value, precision):
    rounded = round(float(value), precision)
    if rounded == 0.0:
        rounded = 0.0  # avoid printing "-0.0000"
    return f"{rounded:.{precision}f}"


def format_array(A, precision=DEFAULT_PRECISION):
    """Return the matrix values as an aligned string with fixed decimals."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    if M.ndim != 2:
        raise ValueError("format_array requires a 1-D or 2-D array")
    if M.size == 0:
        return ""
    cells = [[_format_value(v, precision) for v in row] for row in M]
    widths = [max(len(cells[i][j]) for i in range(M.shape[0])) for j in range(M.shape[1])]
    lines = ["  ".join(c.rjust(w) for c, w in zip(row, widths)) for row in cells]
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    return int(np.linalg.matrix_rank(M))
