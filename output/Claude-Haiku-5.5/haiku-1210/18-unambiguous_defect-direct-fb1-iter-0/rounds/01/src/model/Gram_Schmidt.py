import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R of shape (n, n) upper triangular, such that A = Q @ R.
    Requires A to have full column rank and rows >= columns.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires rows >= columns")

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v < tol:
            raise ValueError("matrix is rank deficient; Gram-Schmidt cannot proceed")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
