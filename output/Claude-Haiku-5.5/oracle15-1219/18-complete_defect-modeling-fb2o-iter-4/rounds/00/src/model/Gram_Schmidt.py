import numpy as np


def gram_schmidt(A):
    """Reduced QR factorization by the modified Gram-Schmidt process.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal columns (m x n)
    and R is upper triangular (n x n). Requires m >= n and linearly
    independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = max(m, n) * np.finfo(float).eps * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
