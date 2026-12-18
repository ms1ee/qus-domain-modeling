"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x k with orthonormal
    columns (zero columns for linearly dependent inputs) and R is k x n
    upper-triangular, with k = min(m, n).
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = V.shape
    k = min(m, n)
    eps = 1e-12

    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)

    for j in range(k):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for c in range(j + 1, n):
            R[j, c] = Q[:, j] @ V[:, c]
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
