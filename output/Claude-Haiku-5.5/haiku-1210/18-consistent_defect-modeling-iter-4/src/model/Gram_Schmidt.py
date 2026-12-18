"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute a QR decomposition of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R. For an m x n matrix with k = min(m, n),
    Q is m x k with orthonormal columns (zero columns are produced for
    linearly dependent input columns) and R is k x n upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    eps = 1e-12

    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = np.dot(Q[:, i], v)
            v -= R[i, j] * Q[:, i]
        if j < k:
            norm_v = np.linalg.norm(v)
            R[j, j] = norm_v
            if norm_v > eps:
                Q[:, j] = v / norm_v
            else:
                R[j, j] = 0.0
                Q[:, j] = 0.0

    return Q, R
