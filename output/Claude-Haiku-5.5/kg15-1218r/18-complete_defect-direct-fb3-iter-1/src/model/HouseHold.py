"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """
    Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    trapezoidal matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x <= eps:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v <= eps:
            continue
        v /= norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0 if False else R[k + 1:, k]
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    # Clean up numerical noise below the diagonal.
    for j in range(n):
        for i in range(j + 1, m):
            R[i, j] = 0.0

    return Q, R
