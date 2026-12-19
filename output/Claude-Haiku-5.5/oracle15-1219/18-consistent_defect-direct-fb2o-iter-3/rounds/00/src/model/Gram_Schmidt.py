"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have full column rank and rows >= columns.
    Returns (Q, R) with Q of shape (m, n) having orthonormal columns and
    R upper triangular of shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    eps = np.finfo(float).eps
    tol = eps * max(m, n) * max(float(np.linalg.norm(A)), 1.0)

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_vj = float(np.linalg.norm(V[:, j]))
        if norm_vj <= tol:
            raise ValueError("matrix is rank deficient; Gram-Schmidt cannot proceed")
        R[j, j] = norm_vj
        Q[:, j] = V[:, j] / norm_vj
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
