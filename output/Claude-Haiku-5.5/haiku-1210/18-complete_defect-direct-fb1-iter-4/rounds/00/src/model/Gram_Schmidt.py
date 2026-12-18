import numpy as np


def gram_schmidt(A):
    """QR decomposition via the modified Gram-Schmidt process.

    For an m x n matrix with m >= n, returns the reduced factors
    (Q, R) with Q of shape m x n (orthonormal columns), R of shape n x n
    (upper triangular), such that A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = float(Q[:, i] @ v)
            v -= R[i, j] * Q[:, i]
        norm_v = float(np.linalg.norm(v))
        if norm_v <= tol:
            raise ValueError("matrix columns are linearly dependent; QR factorization fails")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
