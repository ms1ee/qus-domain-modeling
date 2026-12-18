"""QR decomposition based on the classical Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition of A (m x n, m >= n) with Gram-Schmidt.

    Returns (Q, R) with Q of shape m x n having orthonormal columns,
    R of shape n x n upper triangular, and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent or
    if the matrix has more columns than rows.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    tol = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = np.dot(Q[:, i], A[:, j])
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v < tol:
            raise ValueError(
                "Gram-Schmidt failed: columns are linearly dependent (column %d)" % (j + 1)
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
