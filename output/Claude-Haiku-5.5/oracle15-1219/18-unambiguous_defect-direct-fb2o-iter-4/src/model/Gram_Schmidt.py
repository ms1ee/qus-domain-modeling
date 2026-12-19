import numpy as np


def gram_schmidt(A, eps=1e-12):
    """
    QR decomposition based on (modified) Gram-Schmidt orthogonalization.

    Returns (Q, R) with A = Q @ R, where Q has orthonormal non-zero columns
    (zero columns are returned for linearly dependent inputs) and R is upper
    triangular. A must have at least as many rows as columns.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    V = A.copy()
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        R[j, j] = norm_v
        if norm_v > eps:
            Q[:, j] = V[:, j] / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = np.dot(Q[:, j], V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
