"""Orthogonal reduction via Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is orthogonal (m x m) and R is upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < eps:
            continue
        v /= nv
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
