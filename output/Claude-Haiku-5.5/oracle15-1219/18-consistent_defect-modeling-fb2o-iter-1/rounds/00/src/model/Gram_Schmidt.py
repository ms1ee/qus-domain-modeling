"""QR decomposition based on the modified Gram-Schmidt process."""
import numpy as np


def gram_schmidt(A):
    """Return reduced (Q, R) with A = Q @ R.

    Q is m x n with orthonormal columns (for linearly independent columns)
    and R is n x n upper triangular. Requires m >= n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    V = A
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    eps = 1e-12

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
