"""Auxiliary utilities: formatted output and matrix rank calculation."""

import numpy as np


class MatrixFormatter:
    """Formats matrix values as text with a fixed number of decimals."""

    def __init__(self, decimal_precision=6):
        self.decimal_precision = int(decimal_precision)

    def format_array(self, A):
        A = np.atleast_2d(np.asarray(A, dtype=float))
        # Adding 0.0 converts negative zero to positive zero for clean output.
        rounded = np.round(A, self.decimal_precision) + 0.0
        fmt = "{:." + str(self.decimal_precision) + "f}"
        lines = []
        for row in rounded:
            lines.append("  ".join(fmt.format(float(v)) for v in row))
        return "\n".join(lines)


class RankCalculator:
    """Computes the numerical rank of a matrix."""

    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def rank(self, A):
        A = np.atleast_2d(np.asarray(A, dtype=float))
        if A.size == 0:
            return 0
        if self.tolerance is None:
            return int(np.linalg.matrix_rank(A))
        return int(np.linalg.matrix_rank(A, tol=float(self.tolerance)))


def print_array(A):
    """Print only the values of A to stdout."""
    print(MatrixFormatter().format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    return RankCalculator().rank(A)
