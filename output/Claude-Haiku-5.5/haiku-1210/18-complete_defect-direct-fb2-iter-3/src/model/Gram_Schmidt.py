"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition A = Q @ R via modified Gram-Schmidt.

    A must be m x n with m >= n and full column rank.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R upper triangular of shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.size == 0:
        raise ValueError("Gram-Schmidt QR requires a non-empty 2-D matrix.")

    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with at least as many rows as columns."
        )

    tol = np.finfo(float).eps * max(m, n) * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "columns are linearly dependent; Gram-Schmidt QR requires full column rank"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
