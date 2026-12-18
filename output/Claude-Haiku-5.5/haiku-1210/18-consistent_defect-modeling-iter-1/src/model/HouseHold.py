"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = np.finfo(float).eps * max(m, n) * max(np.linalg.norm(R), 1.0)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x <= eps:
            R[k + 1:, k] = 0.0
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v <= eps:
            R[k + 1:, k] = 0.0
            continue
        v /= norm_v
        # Apply H = I - 2 v v^T from the left to R, and accumulate Q = Q H.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
