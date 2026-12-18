"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition via Householder reflections.

    Returns (Q, R) with A = Q @ R, Q orthogonal of shape m x m and R upper
    triangular of shape m x n.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        x = R[j:, j]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)

    return Q, np.triu(R)
