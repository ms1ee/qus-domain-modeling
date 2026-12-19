"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition with modified Gram-Schmidt.

    For an m x n matrix A with k = min(m, n), returns (Q, R) where
    Q is m x k with orthonormal columns (zero columns for numerically
    dependent inputs) and R is k x n upper-triangular, such that A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    V = A.copy()

    for i in range(k):
        r = float(np.linalg.norm(V[:, i]))
        R[i, i] = r
        if r > tol:
            Q[:, i] = V[:, i] / r
        else:
            Q[:, i] = 0.0
        R[i, i + 1:] = Q[:, i] @ V[:, i + 1:]
        V[:, i + 1:] -= np.outer(Q[:, i], R[i, i + 1:])

    return Q, R
