"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of an m x n matrix via Householder reflections.

    Returns (Q, R) with Q orthogonal of shape m x m, R of shape m x n upper
    triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    if m == 0 or n == 0:
        raise ValueError("Householder reduction requires a non-empty matrix.")

    Q = np.eye(m)
    for k in range(min(m - 1, n)):
        x = R[k:, k]
        x_norm = np.linalg.norm(x)
        if x_norm == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * x_norm
        v = x.copy()
        v[0] -= alpha
        v_norm = np.linalg.norm(v)
        if v_norm == 0.0:
            continue
        v /= v_norm

        # R <- H R with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
