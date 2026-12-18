"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using Gram-Schmidt.

    A must have full column rank and rows >= columns.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R of shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "matrix columns are linearly dependent; Gram-Schmidt cannot proceed"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
