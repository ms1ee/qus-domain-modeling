"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute the thin QR decomposition with Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns
    (zero columns are returned for linearly dependent inputs) and R is
    upper triangular with shape n x n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR factorization requires a 2-D matrix.")
    m, n = A.shape

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = v / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
    return Q, R
