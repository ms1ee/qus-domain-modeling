import numpy as np


def print_array(A):
    """Print only the values of A, formatted with fixed decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(f"{float(v):12.4f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
