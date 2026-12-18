import numpy as np

EPS = 1e-12


def gram_schmidt(A):
    """
    QR decomposition via (modified) Gram-Schmidt orthogonalization.

    Returns (Q, R) with Q of size m x n (orthonormal columns) and
    R upper triangular n x n, such that A = Q @ R.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        R[j, j] = np.linalg.norm(v)
        if R[j, j] < EPS:
            raise ValueError("matrix columns are linearly dependent")
        Q[:, j] = v / R[j, j]
    return Q, R
