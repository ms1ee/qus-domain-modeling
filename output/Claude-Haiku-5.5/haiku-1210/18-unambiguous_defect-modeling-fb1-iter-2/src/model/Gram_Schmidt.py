import numpy as np


def gram_schmidt(A):
    """
    QR decomposition via modified Gram-Schmidt.
    Returns (Q, R) with A = Q @ R. Q is m x k with orthonormal columns
    (zero columns for linearly dependent inputs), R is k x n, k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        v = A[:, j].copy()
        limit = min(j, k)
        for i in range(limit):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            norm_v = float(np.linalg.norm(v))
            R[j, j] = norm_v
            if norm_v > tol:
                Q[:, j] = v / norm_v
            else:
                R[j, j] = 0.0
                Q[:, j] = 0.0
    return Q, R
