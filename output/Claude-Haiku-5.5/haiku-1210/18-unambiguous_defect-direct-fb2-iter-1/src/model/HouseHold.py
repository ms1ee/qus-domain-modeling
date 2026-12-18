"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition A = Q @ R using Householder reflections.

    Returns
    -------
    Q : ndarray, shape (m, m) orthogonal
    R : ndarray, shape (m, n) upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    tiny = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < tiny:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < tiny:
            continue
        v /= nv
        # Apply H = I - 2 v v^T to R from the left and accumulate Q = Q H.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
