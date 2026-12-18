"""QR decomposition based on the modified Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have at least as many rows as columns. Returns Q (m x n, orthonormal
    columns, zero columns for linearly dependent inputs) and R (n x n upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    Q = A
    R = np.zeros((n, n))
    eps = 1e-12
    for j in range(n):
        norm = np.linalg.norm(Q[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] /= norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ Q[:, k]
            Q[:, k] -= R[j, k] * Q[:, j]
    return Q, R
