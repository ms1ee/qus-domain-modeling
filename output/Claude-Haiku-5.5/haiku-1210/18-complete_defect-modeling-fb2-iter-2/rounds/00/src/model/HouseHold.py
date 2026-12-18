"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal of shape (m, m)
    and R is upper triangular of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] = v[0] - alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v = v / vnorm

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] = R[k:, :] - 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] = Q[:, k:] - 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
