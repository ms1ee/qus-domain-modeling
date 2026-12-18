"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition A = Q @ R using Householder reflections.

    Returns:
        Q: (m, m) orthogonal
        R: (m, n) upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        # Choose sign to avoid cancellation
        alpha = -normx if x[0] >= 0.0 else normx
        v = x.copy()
        v[0] -= alpha
        vn = float(np.linalg.norm(v))
        if vn == 0.0:
            continue
        v /= vn

        # R <- H R, with H = I - 2 v v^T acting on rows k:
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        R[k, k] = alpha

        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
