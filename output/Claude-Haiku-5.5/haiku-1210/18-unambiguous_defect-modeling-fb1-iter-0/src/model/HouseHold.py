"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    eps = 1e-15

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv < eps:
            continue
        v /= nv
        # Apply H = I - 2 v v^T to R from the left (rows k:)
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
