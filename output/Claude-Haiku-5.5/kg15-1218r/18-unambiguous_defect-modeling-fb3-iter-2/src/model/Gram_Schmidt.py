"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m x n, m >= n, full column rank).

    Returns (Q, R) with Q of shape m x n having orthonormal columns,
    R of shape n x n upper triangular, and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")
    if n == 0:
        return np.zeros((m, 0)), np.zeros((0, 0))

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                "Matrix columns are linearly dependent; Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
