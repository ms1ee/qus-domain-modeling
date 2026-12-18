"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute A = Q @ R.

    For an m x n matrix with k = min(m, n):
        Q: m x k with orthonormal columns (zero columns for linearly dependent input).
        R: k x n upper-trapezoidal matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        upper = min(j, k)
        for i in range(upper):
            R[i, j] = float(np.dot(Q[:, i], v))
            v -= R[i, j] * Q[:, i]
        if j < k:
            norm = float(np.linalg.norm(v))
            R[j, j] = norm
            if norm > _EPS:
                Q[:, j] = v / norm
            else:
                Q[:, j] = 0.0
                R[j, j] = 0.0
    return Q, R
