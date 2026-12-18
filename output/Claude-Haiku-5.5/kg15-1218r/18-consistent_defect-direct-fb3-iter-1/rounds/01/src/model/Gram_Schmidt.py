import numpy as np


def gram_schmidt(A):
    """
    QR decomposition via the (modified) Gram-Schmidt process.

    For an m x n matrix with m >= n and linearly independent columns, returns
    (Q, R) with Q of shape m x n (orthonormal columns), R of shape n x n
    (upper triangular), and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
