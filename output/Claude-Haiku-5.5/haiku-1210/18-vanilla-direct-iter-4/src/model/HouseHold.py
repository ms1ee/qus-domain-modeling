"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """
    Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * normx
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to R from the left (rows k..m-1).
        R[k:, :] -= (2.0 / vv) * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H (H is symmetric).
        Q[:, k:] -= (2.0 / vv) * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
