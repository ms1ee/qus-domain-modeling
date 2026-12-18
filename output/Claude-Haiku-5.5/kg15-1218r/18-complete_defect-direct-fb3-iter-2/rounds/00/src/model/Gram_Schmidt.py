"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R via Gram-Schmidt.

    A must have full column rank and at least as many rows as columns.

    Returns:
        (Q, R) with Q of shape (m, n) having orthonormal columns and R of
        shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if n == 0 or m == 0:
        raise ValueError("matrix is empty")
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; QR decomposition undefined")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
