"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have full column rank with m >= n.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R of shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] <= tol:
            raise ValueError("columns of the matrix are linearly dependent")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
