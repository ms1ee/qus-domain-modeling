"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns (m x n) and R is upper triangular (n x n).
    Requires linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    tol = max(m, n) * np.finfo(float).eps * (np.linalg.norm(A) + 1.0)

    for j in range(n):
        v = V[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
