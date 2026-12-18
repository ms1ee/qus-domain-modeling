"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR decomposition of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue

        # Apply H = I - 2 v v^T / (v^T v) to R from the left.
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        R[k, k] = alpha

        # Accumulate Q = Q @ H.
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)

    return Q, R
