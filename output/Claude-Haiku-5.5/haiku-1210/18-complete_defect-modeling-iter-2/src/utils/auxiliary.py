import numpy as np


class MatrixFormatter:
    """Formats matrix values as text."""

    def __init__(self, precision=4, separator="  "):
        self.precision = precision
        self.separator = separator

    def format(self, A):
        M = np.asarray(A, dtype=float)
        if M.ndim == 1:
            M = M.reshape(1, -1)
        fmt = f"{{:>{self.precision + 8}.{self.precision}f}}"
        lines = []
        for row in M:
            lines.append(self.separator.join(fmt.format(float(v)) for v in row))
        return "\n".join(lines)


_DEFAULT_FORMATTER = MatrixFormatter()


def print_array(A):
    """Print only the values of A to stdout, formatted row by row."""
    print(_DEFAULT_FORMATTER.format(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
