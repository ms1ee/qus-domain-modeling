"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and R is
    m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    eps = 1e-14

    for j in range(min(m, n)):
        x = R[j:, j].copy()
        norm_x = np.linalg.norm(x)
        if norm_x < eps:
            R[j + 1:, j] = 0.0
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn < eps:
            R[j + 1:, j] = 0.0
            continue
        v /= vn

        # R <- H R, H = I - 2 v v^T acting on rows j..m-1
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        # Q <- Q H
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)
        R[j + 1:, j] = 0.0

    return Q, R
