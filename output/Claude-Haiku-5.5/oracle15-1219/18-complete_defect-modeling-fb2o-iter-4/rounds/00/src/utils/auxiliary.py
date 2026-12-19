import numpy as np


def format_array(A, precision=6):
    """Return the values of A as a formatted multi-line string (values only)."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    width = precision + 6
    lines = []
    for row in A:
        cells = [f"{x:{width}.{precision}f}" for x in row]
        lines.append("  ".join(cells))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout, one matrix row per line."""
    print(format_array(A))


def rank_of_matrix(A):
    """Numerical rank of A computed from its singular values."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    s = np.linalg.svd(A, compute_uv=False)
    if s.size == 0 or s.max() == 0.0:
        return 0
    tol = max(A.shape) * np.finfo(float).eps * s.max()
    return int(np.sum(s > tol))
