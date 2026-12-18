"""QR decomposition via the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute A = Q @ R with Q (m x n) having orthonormal columns and
    R (n x n) upper triangular. Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got shape {m}x{n}"
        )

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j} is numerically zero "
                "after orthogonalization)"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
