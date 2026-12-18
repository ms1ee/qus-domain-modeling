"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape m x n with orthonormal
    columns and R of shape n x n upper triangular.
    Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}"
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j} vanishes)"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
