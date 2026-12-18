"""QR decomposition based on (modified) Gram-Schmidt orthogonalization.

For an m x n matrix A (m >= n assumed for full column rank), returns
Q (m x n) with orthonormal columns and upper triangular R (n x n)
such that A = Q @ R.  Columns that are numerically dependent are
replaced by zero columns in Q.
"""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R using modified Gram-Schmidt."""
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix.")
    m, n = V.shape
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        v = V[:, j].copy()
        for i in range(j):
            R[i, j] = np.dot(Q[:, i], v)
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = v / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
    return Q, R
