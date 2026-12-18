"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    For an m x n matrix A: Q is m x n with orthonormal columns (zero columns
    where A is linearly dependent) and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("A must be a two-dimensional matrix")
    m, n = A.shape

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = 1e-12 * scale

    for j in range(n):
        for i in range(j):
            R[i, j] = Q[:, i] @ V[:, j]
            V[:, j] -= R[i, j] * Q[:, i]
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > tol:
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
