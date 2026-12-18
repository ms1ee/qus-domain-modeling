"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A via modified Gram-Schmidt.

    A must have full column rank and satisfy rows >= cols.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    tol = 1e-12 * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = float(np.linalg.norm(v))
        if norm_v <= tol:
            raise ValueError(
                "Gram-Schmidt failed: matrix does not have full column rank."
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
