"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    Returns (Q, R) where Q is m x n with orthonormal non-zero columns
    (columns corresponding to linearly dependent input columns are zero)
    and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    eps = np.finfo(float).eps

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        tol = 1e-12 * max(np.linalg.norm(A[:, j]), 1.0) + eps
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
    return Q, R
