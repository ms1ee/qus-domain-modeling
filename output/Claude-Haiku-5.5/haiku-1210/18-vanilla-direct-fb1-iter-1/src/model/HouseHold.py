"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -normx if x[0] >= 0 else normx
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm

        # R <- H R on the active block, H = I - 2 v v^T
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H on the active block
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0
        R[k, k] = alpha

    R = np.triu(R)
    return Q, R
