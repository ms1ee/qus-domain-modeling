"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns (m x n) and R is upper triangular (n x n).
    Requires rows >= columns and linearly independent columns.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("A must be a 2-D matrix")
    m, n = V.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    scale = max(1.0, float(np.max(np.abs(V)))) if V.size else 1.0
    tol = max(m, n) * np.finfo(float).eps * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt failed")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
