"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns for linearly independent columns of A; columns
    corresponding to linearly dependent vectors are zero, and the matching
    diagonal entry of R is zero.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR factorization requires a 2-D matrix")
    m, n = A.shape
    tol = 1e-12

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = V[:, j] / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
