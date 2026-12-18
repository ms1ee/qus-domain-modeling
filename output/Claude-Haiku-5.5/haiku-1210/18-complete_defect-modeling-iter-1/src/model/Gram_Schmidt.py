"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR factorization of A via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x k with orthonormal
    columns (k = min(m, n)) and R is k x n upper-trapezoidal.
    Columns that are numerically dependent yield zero columns in Q.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)
    V = A.copy()

    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(k):
        r = float(np.linalg.norm(V[:, j]))
        R[j, j] = r
        if r > tol:
            Q[:, j] = V[:, j] / r
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for c in range(j + 1, n):
            R[j, c] = float(Q[:, j] @ V[:, c])
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
