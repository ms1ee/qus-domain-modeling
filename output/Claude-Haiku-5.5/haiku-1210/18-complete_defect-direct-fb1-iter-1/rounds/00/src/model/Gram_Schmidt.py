"""QR decomposition via the modified Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns (m x n)
    and R is upper-triangular (n x n). Requires m >= n and linearly
    independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError(
                f"columns are linearly dependent (column {j} vanishes); "
                "Gram-Schmidt QR cannot proceed"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
