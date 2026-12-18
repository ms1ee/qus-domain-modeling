"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q R using Householder reflections.

    Args:
        A: numpy float array of shape (m, n).

    Returns:
        (Q, R): Q of shape (m, m) orthogonal, R of shape (m, n) upper
        trapezoidal, such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-300

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < eps:
            continue
        v /= vnorm

        # Apply H = I - 2 v v^T to R from the left.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k, k] = alpha
        R[k + 1:, k] = 0.0

        # Accumulate Q = Q H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
