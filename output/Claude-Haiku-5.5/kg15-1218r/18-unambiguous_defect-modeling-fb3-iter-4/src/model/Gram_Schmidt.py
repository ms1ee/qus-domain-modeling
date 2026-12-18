"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A, tol=1e-12):
    """Compute the reduced QR decomposition of A using modified Gram-Schmidt.

    Requires rows >= columns and full column rank.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        col_norm = np.linalg.norm(A[:, j])
        if norm_v == 0.0 or norm_v <= tol * col_norm:
            raise ValueError(
                "Gram-Schmidt QR failed: matrix is rank deficient "
                f"(column {j + 1} is linearly dependent)."
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
