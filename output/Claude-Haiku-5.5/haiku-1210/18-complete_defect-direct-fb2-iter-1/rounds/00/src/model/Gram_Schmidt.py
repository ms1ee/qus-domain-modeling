"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m >= n) via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape m x n (orthonormal columns) and R of shape
    n x n (upper triangular), such that A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("gram_schmidt requires a matrix with at least as many rows as columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "gram_schmidt failed: columns of the matrix are linearly dependent"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
