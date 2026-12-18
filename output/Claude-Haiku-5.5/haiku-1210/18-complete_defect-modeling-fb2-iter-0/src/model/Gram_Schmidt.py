"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a QR factorization A = Q @ R using modified Gram-Schmidt.

    Returns (Q, R) where Q has orthonormal columns (zero columns are used for
    linearly dependent directions) and R is upper triangular.
    For an m x n input, Q is m x n and R is n x n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-dimensional matrix")
    m, n = A.shape

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    scale = max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)
    tol = 1e-12 * scale

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > tol:
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
