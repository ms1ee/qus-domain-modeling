"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition via modified Gram-Schmidt.

    For an m x n matrix with m >= n and linearly independent columns,
    returns (Q, R) with Q of size m x n having orthonormal columns,
    R upper triangular of size n x n, and A = Q @ R.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1}); "
                "Gram-Schmidt QR requires full column rank"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
