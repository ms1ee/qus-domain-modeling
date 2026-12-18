"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-12


def householder_reflection(A):
    """Compute a full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal (m x m) and
    R is upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        v_norm = np.linalg.norm(v)
        if v_norm < _EPS:
            continue
        v /= v_norm

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
