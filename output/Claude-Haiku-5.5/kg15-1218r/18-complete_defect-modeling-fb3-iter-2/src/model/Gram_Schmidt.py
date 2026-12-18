"""QR decomposition based on the modified Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m >= n, full column rank).

    Returns (Q, R) with A = Q @ R, Q having orthonormal columns (m x n)
    and R upper triangular (n x n).
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.max(np.abs(A)))) if A.size else 1e-12

    for j in range(n):
        v = V[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        if norm <= tol:
            raise ValueError(
                "Gram-Schmidt failed: matrix columns are linearly dependent"
            )
        R[j, j] = norm
        Q[:, j] = v / norm

    return Q, R
