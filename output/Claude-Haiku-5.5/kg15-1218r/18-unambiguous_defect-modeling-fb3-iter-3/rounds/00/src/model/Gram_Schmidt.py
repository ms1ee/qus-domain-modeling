"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    Requires a matrix with rows >= columns.
    Columns that are numerically zero (rank deficiency) produce zero columns in Q.

    Returns:
        (Q, R) with Q of shape m x n and R of shape n x n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    eps = 1e-12
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
