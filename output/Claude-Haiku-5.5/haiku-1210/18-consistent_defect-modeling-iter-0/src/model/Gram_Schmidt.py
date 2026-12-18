import numpy as np


def gram_schmidt(A):
    """
    Reduced QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape (m, n) with orthonormal columns
    (zero columns for linearly dependent inputs) and R upper triangular (n, n).
    Requires m >= n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    eps = np.finfo(float).eps
    V = A
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        R[j, j] = norm_v
        if norm_v > eps:
            Q[:, j] = V[:, j] / norm_v
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
