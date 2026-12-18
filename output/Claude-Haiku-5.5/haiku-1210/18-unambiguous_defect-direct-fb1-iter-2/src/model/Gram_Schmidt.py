import numpy as np


def gram_schmidt(A):
    """QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of size m x n with orthonormal columns,
    and R upper triangular of size n x n. Requires m >= n and linearly
    independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = A.copy()
    R = np.zeros((n, n), dtype=float)
    tol = max(m, n) * np.finfo(float).eps * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm = float(np.linalg.norm(Q[:, j]))
        if norm <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt failed")
        R[j, j] = norm
        Q[:, j] /= norm
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ Q[:, k])
            Q[:, k] -= R[j, k] * Q[:, j]

    return Q, R
