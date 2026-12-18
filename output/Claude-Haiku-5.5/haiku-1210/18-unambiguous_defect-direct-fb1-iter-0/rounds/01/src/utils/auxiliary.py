import numpy as np


def print_array(A):
    """Print only the values of matrix A, formatted with 4 decimal places."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        cells = []
        for v in row:
            text = f"{v:.4f}"
            if text == "-0.0000":
                text = "0.0000"
            cells.append(f"{text:>11}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
