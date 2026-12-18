"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n) via Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if n == 0 or m == 0:
        raise ValueError("matrix is empty")
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}"
        )

    eps = 1e-12
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm < eps:
            raise ValueError("columns of the matrix are linearly dependent")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
