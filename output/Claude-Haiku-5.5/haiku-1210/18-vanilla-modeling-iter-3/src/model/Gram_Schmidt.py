"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a QR factorization A = Q @ R using modified Gram-Schmidt.

    For an m x n input, returns Q (m x n) with orthonormal columns (zero columns
    for linearly dependent inputs) and upper-triangular R (n x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a two-dimensional matrix.")
    m, n = A.shape

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = 1e-12 * scale

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm > tol:
            R[j, j] = norm
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
