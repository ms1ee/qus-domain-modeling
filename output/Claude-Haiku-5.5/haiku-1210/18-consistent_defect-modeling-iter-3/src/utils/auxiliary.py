"""Auxiliary computations: matrix formatting and rank."""

import numpy as np


class MatrixFormatter:
    """Formats matrices with a consistent number of decimal places."""

    def __init__(self, decimal_precision=6):
        if decimal_precision < 0:
            raise ValueError("decimal_precision must be non-negative")
        self.decimal_precision = int(decimal_precision)

    def _fmt(self, x):
        s = f"{x:.{self.decimal_precision}f}"
        if float(s) == 0.0:
            s = f"{0.0:.{self.decimal_precision}f}"  # avoid printing -0.000000
        return s

    def format(self, A):
        M = np.asarray(A, dtype=float)
        if M.ndim == 1:
            M = M.reshape(1, -1)
        if M.ndim != 2:
            raise ValueError("matrix must be 2-dimensional")
        if M.shape[0] == 0 or M.shape[1] == 0:
            return ""
        cells = [[self._fmt(x) for x in row] for row in M]
        widths = [max(len(cells[i][j]) for i in range(len(cells))) for j in range(M.shape[1])]
        lines = ["  ".join(c.rjust(w) for c, w in zip(row, widths)) for row in cells]
        return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout using consistent decimal precision."""
    print(MatrixFormatter().format(A))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
