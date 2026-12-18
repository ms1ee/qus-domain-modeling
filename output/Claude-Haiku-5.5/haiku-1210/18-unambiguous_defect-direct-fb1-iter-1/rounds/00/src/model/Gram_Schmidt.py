"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a reduced QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns
    (zero columns for linearly dependent input columns) and R is upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    Q = A.copy()
    R = np.zeros((n, n))
    eps = 1e-12

    for j in range(n):
        norm = np.linalg.norm(Q[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = Q[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = np.dot(Q[:, j], Q[:, k])
            Q[:, k] = Q[:, k] - R[j, k] * Q[:, j]

    return Q, R
