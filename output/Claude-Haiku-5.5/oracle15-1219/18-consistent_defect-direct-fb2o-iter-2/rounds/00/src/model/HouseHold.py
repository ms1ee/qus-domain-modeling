"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute A = Q @ R using Householder reflections.

    A is m x n. Returns Q (m x m, orthogonal) and R (m x n, upper triangular).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < eps:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn < eps:
            continue
        v /= vn
        H = np.eye(m - k) - 2.0 * np.outer(v, v)
        R[k:, :] = H @ R[k:, :]
        Q[:, k:] = Q[:, k:] @ H
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
