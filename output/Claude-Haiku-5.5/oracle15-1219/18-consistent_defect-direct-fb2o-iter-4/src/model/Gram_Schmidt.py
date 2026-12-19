"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n) via Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.

    Raises ValueError if A has fewer rows than columns or is rank deficient.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for k in range(n):
        v = A[:, k].copy()
        for j in range(k):
            R[j, k] = Q[:, j] @ v
            v -= R[j, k] * Q[:, j]
        norm = np.linalg.norm(v)
        if norm < 1e-12:
            raise ValueError("Matrix columns are linearly dependent; Gram-Schmidt failed")
        R[k, k] = norm
        Q[:, k] = v / norm

    return Q, R
