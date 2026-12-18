import numpy as np

PRECISION = 4


def _as_2d(A):
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    return A


def print_array(A):
    """Print only the values of A with consistent decimal precision."""
    A = _as_2d(A)
    threshold = 0.5 * 10 ** (-PRECISION)
    for row in A:
        cells = []
        for v in row:
            v = 0.0 if abs(v) < threshold else float(v)
            cells.append(f"{v:.{PRECISION}f}")
        print("  ".join(cells))


def print_array_full(A):
    """Print the values of A at full floating-point precision."""
    A = _as_2d(A)
    for row in A:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    A = _as_2d(A)
    return int(np.linalg.matrix_rank(A))
