"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-14


def householder_reflection(A):
    """Compute a full QR decomposition with Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x

        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v < _EPS:
            continue
        v /= norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H, acting on columns k..m-1.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    return Q, R
