"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_qr(A):
    """Householder QR: returns full Q (m x m) and R (m x n) with A = Q @ R."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_qr expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < eps:
            continue
        v /= vnorm
        # Apply H = I - 2 v v^T to R from the left
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R using Householder reflections."""
    return householder_qr(A)
