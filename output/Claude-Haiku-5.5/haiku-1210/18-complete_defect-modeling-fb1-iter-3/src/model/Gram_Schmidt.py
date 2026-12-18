"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR factorization A = Q @ R.

    A must have at least as many rows as columns. Q is m x n with
    orthonormal columns (zero columns for linearly dependent input) and
    R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got shape {m}x{n}"
        )

    eps = np.finfo(float).eps
    tol = max(m, n) * eps * max(np.linalg.norm(A), 1.0)

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        R[j, j] = norm_v
        if norm_v > tol:
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
