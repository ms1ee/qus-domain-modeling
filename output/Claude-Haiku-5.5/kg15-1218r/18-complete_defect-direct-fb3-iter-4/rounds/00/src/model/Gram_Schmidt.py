"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    Requires m >= n. Returns Q (m x n, orthonormal columns) and R (n x n, upper triangular).
    Columns that are numerically linearly dependent yield zero columns in Q and a
    zero diagonal entry in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = V[:, j] / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
