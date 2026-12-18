import numpy as np


def gram_schmidt(A):
    """QR decomposition via modified Gram-Schmidt.

    For an m x n matrix with m >= n and linearly independent columns,
    returns (Q, R) with Q of size m x n (orthonormal columns), R of size
    n x n (upper triangular) and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt QR fails")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
