"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-14


def householder_reflection(A):
    """Compute a full QR decomposition using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        sigma = np.linalg.norm(x)
        if sigma < _EPS:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * sigma
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < _EPS:
            continue
        v /= nv

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
