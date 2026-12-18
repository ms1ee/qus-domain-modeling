"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A (m x n) using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    if m == 0 or n == 0:
        raise ValueError("matrix is empty")

    Q = np.eye(m)
    eps = 1e-300

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        x_norm = np.linalg.norm(x)
        if x_norm < eps:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * x_norm
        v = x.copy()
        v[0] -= alpha
        v_norm = np.linalg.norm(v)
        if v_norm < eps:
            continue
        v /= v_norm

        # Apply H = I - 2 v v^T to R from the left
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
