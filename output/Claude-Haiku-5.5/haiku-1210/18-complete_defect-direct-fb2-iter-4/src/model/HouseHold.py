"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper trapezoidal, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m, dtype=float)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x <= eps:
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v <= eps:
            continue
        v /= norm_v

        # Apply H = I - 2 v v^T to the remaining part of R.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k, k] = alpha
        R[k + 1:, k] = 0.0

    return Q, R
