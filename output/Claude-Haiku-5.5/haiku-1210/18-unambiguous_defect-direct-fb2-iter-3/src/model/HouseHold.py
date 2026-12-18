"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR factorization A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is an m x m orthogonal matrix and R is an m x n
    upper triangular (trapezoidal) matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v = v / norm_v
        # Apply H = I - 2 v v^T to the remaining rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
