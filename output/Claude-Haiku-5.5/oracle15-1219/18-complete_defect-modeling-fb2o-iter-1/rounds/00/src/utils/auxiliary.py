import numpy as np


def print_array(A):
    """Prints only the values of A to stdout, one row per line."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return
    for row in arr:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A) -> int:
    """Returns the numerical rank of A."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
