"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute a reduced QR decomposition with modified Gram-Schmidt.

    Let k = min(m, n). Returns (Q, R) with A = Q @ R, where
      - Q is m x k with orthonormal columns (a column is zero when the
        corresponding input column is linearly dependent on earlier ones),
      - R is k x n upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    eps = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            r = np.linalg.norm(v)
            R[j, j] = r
            if r > eps:
                Q[:, j] = v / r
            else:
                R[j, j] = 0.0
                Q[:, j] = 0.0

    return Q, R
