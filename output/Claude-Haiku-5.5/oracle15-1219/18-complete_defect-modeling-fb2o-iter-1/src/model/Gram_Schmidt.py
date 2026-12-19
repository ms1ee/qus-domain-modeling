import numpy as np


def gram_schmidt(A):
    """QR decomposition via the modified Gram-Schmidt process.

    Returns (Q, R) with Q of size m x n (orthonormal columns) and
    R of size n x n (upper triangular), so that A = Q @ R.
    Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] <= tol:
            raise ValueError(
                "columns are linearly dependent; Gram-Schmidt QR is undefined")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
