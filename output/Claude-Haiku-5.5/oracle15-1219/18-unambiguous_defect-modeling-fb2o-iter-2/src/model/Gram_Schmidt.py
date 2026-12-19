"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A, tol=1e-12):
    """Compute the thin QR decomposition A = Q @ R using Gram-Schmidt.

    A must have full column rank and at least as many rows as columns.
    Returns (Q, R) with Q of shape (m, n) and R of shape (n, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires rows >= columns.")

    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm <= tol:
            raise ValueError(
                "Gram-Schmidt failed: columns are linearly dependent "
                f"(column {j} is numerically zero after orthogonalization)."
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
