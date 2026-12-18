"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-14


def householder_reflection(A):
    """Compute a full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) with Q orthogonal of shape (m, m) and R upper trapezoidal
    of shape (m, n).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x <= _EPS:
            R[k + 1:, k] = 0.0
            continue

        sign = 1.0 if x[0] >= 0.0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm <= _EPS:
            R[k + 1:, k] = 0.0
            continue
        v /= vnorm

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
