"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R via Householder reflections.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-300

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        norm_v = float(np.linalg.norm(v))
        if norm_v < eps:
            continue
        v = v / norm_v

        # R <- H R on rows k:, where H = I - 2 v v^T
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
