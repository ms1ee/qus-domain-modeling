"""QR decomposition via the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    A must have full column rank and at least as many rows as columns.
    Returns Q (m x n, orthonormal columns) and R (n x n, upper triangular).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        col_norm = np.linalg.norm(A[:, j])
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= 1e-12 * max(1.0, col_norm):
            raise ValueError("columns are linearly dependent")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
