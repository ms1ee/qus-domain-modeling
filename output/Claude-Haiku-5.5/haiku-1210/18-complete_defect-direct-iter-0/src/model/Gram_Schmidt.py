"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns (zero columns
    are returned for linearly dependent input columns) and R is upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    eps = 1e-12

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        R[j, j] = norm_v
        if norm_v > eps:
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
