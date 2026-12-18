"""QR decomposition based on the (modified) Gram-Schmidt process."""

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
        raise ValueError("Gram-Schmidt requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        orig_norm = np.linalg.norm(A[:, j])
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if orig_norm == 0.0 or norm_v <= 1e-10 * orig_norm:
            raise ValueError("matrix columns are linearly dependent")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
