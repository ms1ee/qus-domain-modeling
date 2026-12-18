"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns (m x n) and R is upper triangular (n x n).
    Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A, "fro")))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt failed")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
