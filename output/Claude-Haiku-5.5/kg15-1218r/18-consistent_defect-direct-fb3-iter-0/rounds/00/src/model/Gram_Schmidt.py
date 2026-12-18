import numpy as np


def gram_schmidt(A):
    """
    Reduced QR factorization via the modified Gram-Schmidt process.

    A is m x n with linearly independent columns (m >= n).
    Returns (Q, R) with Q m x n (orthonormal columns), R n x n (upper triangular),
    and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    eps = 1e-12 * max(1.0, float(np.max(np.abs(A)))) if A.size else 1e-12

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm <= eps:
            raise ValueError("columns of A are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        if j + 1 < n:
            R[j, j + 1:] = Q[:, j] @ V[:, j + 1:]
            V[:, j + 1:] -= np.outer(Q[:, j], R[j, j + 1:])

    return Q, R
