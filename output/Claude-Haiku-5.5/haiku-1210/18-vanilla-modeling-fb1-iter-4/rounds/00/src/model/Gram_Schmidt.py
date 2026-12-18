"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    A must have shape (m, n) with m >= n and linearly independent columns.
    Returns Q with shape (m, n) and upper triangular R with shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with rows >= columns"
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "matrix columns are linearly dependent; "
                "Gram-Schmidt QR requires full column rank"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
