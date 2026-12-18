"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


_EPS = 1e-12


def gram_schmidt(A):
    """Reduced QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x n with orthonormal columns
    (zero columns for linearly dependent input columns) and R is n x n upper
    triangular. Requires m >= n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with at least as many rows as columns "
            f"(got {m}x{n})."
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = v / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0

    return Q, R
