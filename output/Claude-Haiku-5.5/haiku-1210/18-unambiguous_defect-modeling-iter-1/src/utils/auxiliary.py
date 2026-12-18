"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def format_array(A) -> str:
    """Return the values of A as a formatted string (one matrix row per line)."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    lines = []
    for row in A:
        lines.append(" ".join(f"{value:>12.{DECIMAL_PRECISION}f}" for value in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
