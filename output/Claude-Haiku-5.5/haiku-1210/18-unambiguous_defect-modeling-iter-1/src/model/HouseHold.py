"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper-triangular (m x n)."""
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x
        v[0] -= alpha
        v_norm = float(np.linalg.norm(v))
        if v_norm == 0.0:
            continue
        v = v / v_norm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
