"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    For an m x n matrix, Q is m x k and R is k x n with k = min(m, n).
    Columns that are numerically linearly dependent yield zero columns in Q.
    Returns (Q, R).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    eps = np.finfo(float).eps * max(m, n, 1) * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        upto = min(j, k) if j < k else k
        for i in range(upto):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            norm = float(np.linalg.norm(v))
            R[j, j] = norm
            if norm > eps:
                Q[:, j] = v / norm
            else:
                R[j, j] = 0.0
                Q[:, j] = 0.0

    return Q, R


def _self_test_placeholder():  # pragma: no cover - not used
    return None
