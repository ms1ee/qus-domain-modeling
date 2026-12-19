"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) with Q orthogonal of shape (m, m) and R upper trapezoidal
    of shape (m, n).
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a two-dimensional matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x
        v[0] -= alpha
        v_norm = np.linalg.norm(v)
        if v_norm == 0:
            continue
        v = v / v_norm

        # Apply H = I - 2 v v^T to the remaining rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = H_1 H_2 ... H_k.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

        R[k + 1:, k] = 0.0

    return Q, R
