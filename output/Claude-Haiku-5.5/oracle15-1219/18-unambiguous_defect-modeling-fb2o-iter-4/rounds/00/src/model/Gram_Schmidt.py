import numpy as np


def gram_schmidt(A):
    """QR decomposition via modified Gram-Schmidt.

    For an m x n matrix with m >= n and linearly independent columns, returns
    (Q, R) with Q of size m x n (orthonormal columns) and R n x n upper
    triangular such that A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt QR cannot proceed.")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
