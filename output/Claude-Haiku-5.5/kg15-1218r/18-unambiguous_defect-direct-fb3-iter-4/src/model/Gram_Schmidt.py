"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A using modified Gram-Schmidt.

    A must have shape (m, n) with m >= n and full column rank.
    Returns (Q, R) with Q of shape (m, n), R of shape (n, n), A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires rows >= columns (m >= n)")

    eps = np.finfo(float).eps
    norm_A = np.linalg.norm(A)
    tol = max(m, n) * eps * (norm_A if norm_A > 0 else 1.0)

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError(
                "columns are linearly dependent (matrix is rank deficient)")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
