"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal (m x m) and
    R is upper trapezoidal (m x n). Works for any m x n matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    tol = 1e-300

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm <= tol:
            continue
        v = v / vnorm

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H, acting on columns k..m-1
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    return Q, R
