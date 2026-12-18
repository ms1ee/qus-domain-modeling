import numpy as np


class MatrixFormatter:
    """Formats matrix values as aligned text."""

    def __init__(self, precision=4):
        if precision < 0:
            raise ValueError("precision must be non-negative")
        self.precision = precision

    def format(self, A):
        M = np.asarray(A, dtype=float)
        if M.ndim == 1:
            M = M.reshape(1, -1)
        if M.ndim != 2:
            raise ValueError("only 1-D or 2-D arrays can be formatted")
        if M.size == 0:
            return ""
        threshold = 0.5 * 10.0 ** (-self.precision)
        width = self.precision + 8
        lines = []
        for row in M:
            cells = []
            for value in row:
                v = float(value)
                if abs(v) < threshold:
                    v = 0.0
                cells.append("{:{w}.{p}f}".format(v, w=width, p=self.precision))
            lines.append(" ".join(cells))
        return "\n".join(lines)


def print_array(A):
    """Print only the values of matrix A to stdout."""
    print(MatrixFormatter().format(A))


def rank_of_matrix(A, tolerance=None):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.ndim != 2:
        raise ValueError("rank requires a 2-D matrix")
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M, tol=tolerance))
