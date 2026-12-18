"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition with modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape (m, n) and R of shape (n, n).
    Requires m >= n. Columns that are numerically dependent yield zero
    columns in Q and a zero diagonal entry in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    eps = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        norm = float(np.linalg.norm(v))
        if norm > eps:
            R[j, j] = norm
            Q[:, j] = v / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
