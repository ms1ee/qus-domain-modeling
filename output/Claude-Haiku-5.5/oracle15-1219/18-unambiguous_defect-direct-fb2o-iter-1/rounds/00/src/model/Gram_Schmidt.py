"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A, tol=1e-12):
    """Compute the thin QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have m >= n and full column rank.
    Returns (Q, R) with Q of shape (m, n) and R of shape (n, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = A.copy()
    R = np.zeros((n, n))
    for j in range(n):
        norm = np.linalg.norm(Q[:, j])
        if norm <= tol:
            raise ValueError("matrix is rank deficient; Gram-Schmidt cannot proceed")
        R[j, j] = norm
        Q[:, j] = Q[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ Q[:, k]
            Q[:, k] = Q[:, k] - R[j, k] * Q[:, j]
    return Q, R
