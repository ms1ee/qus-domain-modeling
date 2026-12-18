"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR factorization A = Q @ R via modified Gram-Schmidt.

    A must have full column rank and m >= n.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and R of
    shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    eps = np.finfo(float).eps * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm <= eps * max(m, 1):
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
