"""Orthogonal reduction based on Householder reflections: A = Q @ R."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal and R of shape (m, n)
    upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        x = R[j:, j].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x.copy()
        v[0] -= alpha
        v_norm_sq = v @ v
        if v_norm_sq == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to R from the left.
        R[j:, j:] -= np.outer(v, (2.0 / v_norm_sq) * (v @ R[j:, j:]))
        # Accumulate Q = Q @ H.
        Q[:, j:] -= np.outer((Q[:, j:] @ v) * (2.0 / v_norm_sq), v)
        R[j + 1:, j] = 0.0
        R[j, j] = alpha

    R[np.abs(R) < 1e-15] = 0.0
    return Q, R
