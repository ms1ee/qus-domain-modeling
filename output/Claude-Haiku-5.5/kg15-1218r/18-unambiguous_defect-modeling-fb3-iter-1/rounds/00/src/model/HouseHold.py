"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def _as_2d_float(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("Input must be a two-dimensional matrix.")
    return arr


def householder_reflection(A):
    """Compute the full QR factorization A = Q R using Householder reflections.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = _as_2d_float(A).copy()
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue

        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm

        # Apply H = I - 2 v v^T to the trailing rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q <- Q H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
