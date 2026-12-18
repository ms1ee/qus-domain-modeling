"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    A must have at least as many rows as columns. Q has orthonormal columns
    (zero columns are returned where A is numerically rank deficient).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    eps = 1e-12
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
