"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute a reduced QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns (m x k)
    and R is upper triangular (k x n), with k = min(m, n).
    Columns that are numerically zero (linearly dependent) yield zero
    columns in Q.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    V = A.copy()
    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(k):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
        for c in range(j + 1, n):
            R[j, c] = Q[:, j] @ V[:, c]
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
