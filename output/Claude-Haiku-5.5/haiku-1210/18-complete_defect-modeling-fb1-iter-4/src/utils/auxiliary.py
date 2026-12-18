"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np

DEFAULT_PRECISION = 4


class MatrixFormatter:
    def __init__(self, precision: int = DEFAULT_PRECISION):
        self.precision = precision

    def format(self, A) -> str:
        A = np.atleast_2d(np.asarray(A, dtype=float))
        if A.size == 0:
            return ""
        p = self.precision
        cells = [[f"{v:.{p}f}" for v in row] for row in A]
        widths = [max(len(cells[i][j]) for i in range(len(cells)))
                  for j in range(len(cells[0]))]
        lines = []
        for row in cells:
            lines.append("  ".join(cell.rjust(widths[j]) for j, cell in enumerate(row)))
        return "\n".join(lines)


class RankCalculator:
    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def compute(self, A) -> int:
        A = np.atleast_2d(np.asarray(A, dtype=float))
        if A.size == 0:
            return 0
        return int(np.linalg.matrix_rank(A, tol=self.tolerance))


def print_array(A):
    """Print only the values of A to stdout."""
    text = MatrixFormatter().format(A)
    if text:
        print(text)


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    return RankCalculator().compute(A)
