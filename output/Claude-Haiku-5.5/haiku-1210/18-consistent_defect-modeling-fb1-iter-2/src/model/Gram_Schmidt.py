"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R using modified Gram-Schmidt.

    Q has orthonormal columns (zero columns for linearly dependent inputs),
    R is upper triangular. Requires rows >= columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = V[:, j] / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
