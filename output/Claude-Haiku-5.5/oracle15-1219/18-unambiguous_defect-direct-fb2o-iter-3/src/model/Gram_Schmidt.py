"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np

EPS = 1e-12


def gram_schmidt(A):
    """Compute a QR decomposition of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R. For an m x n matrix, Q is m x k and
    R is k x n, where k = min(m, n). Columns that are linearly dependent
    on earlier columns produce zero columns in Q and a zero diagonal in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            r = np.linalg.norm(v)
            R[j, j] = r
            if r > EPS:
                Q[:, j] = v / r
            else:
                R[j, j] = 0.0
                Q[:, j] = 0.0
    return Q, R
