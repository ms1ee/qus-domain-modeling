"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    For an m x n matrix, Q is m x k and R is k x n with k = min(m, n).
    Columns that are numerically dependent yield a zero column in Q and a
    zero diagonal entry in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    V = A.copy()

    for j in range(k):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for l in range(j + 1, n):
            R[j, l] = np.dot(Q[:, j], V[:, l])
            V[:, l] -= R[j, l] * Q[:, j]

    return Q, R
