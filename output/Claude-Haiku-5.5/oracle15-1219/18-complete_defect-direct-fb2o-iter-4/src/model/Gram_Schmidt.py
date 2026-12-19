"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A using Gram-Schmidt.

    Returns (Q, R) with A = Q @ R. For an m x n matrix with k = min(m, n),
    Q is m x k with orthonormal columns (zero columns for linearly dependent
    input columns) and R is k x n upper triangular.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = V.shape
    k = min(m, n)
    eps = 1e-12
    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)

    for j in range(k):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for c in range(j + 1, n):
            R[j, c] = float(Q[:, j] @ V[:, c])
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
