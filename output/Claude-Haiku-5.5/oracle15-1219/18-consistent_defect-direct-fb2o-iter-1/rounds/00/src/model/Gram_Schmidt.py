import numpy as np


def gram_schmidt(A):
    """
    QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape (m, n) having orthonormal
    columns and R upper triangular of shape (n, n).
    Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
