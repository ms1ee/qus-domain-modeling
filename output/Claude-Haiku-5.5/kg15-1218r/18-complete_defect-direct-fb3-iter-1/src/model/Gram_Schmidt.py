"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """
    Compute the reduced QR decomposition of A (m x n, m >= n) using
    modified Gram-Schmidt orthogonalization.

    Returns (Q, R) with Q of shape m x n having orthonormal columns,
    R of shape n x n upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    tol = 1e-12 * max(1.0, float(np.max(np.abs(A)))) if A.size else 1e-12
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= tol:
            raise ValueError(
                "Gram-Schmidt QR failed: columns of the matrix are linearly dependent."
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
