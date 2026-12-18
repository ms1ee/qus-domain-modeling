"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a reduced QR factorization A = Q @ R using modified Gram-Schmidt.

    A must have at least as many rows as columns and full column rank.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R of shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError("matrix columns are linearly dependent; "
                             "Gram-Schmidt QR requires full column rank")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
