"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR factorization A = Q @ R using Householder reflections.

    Works for any m x n matrix. Returns (Q, R) with Q of shape (m, m)
    orthogonal and R of shape (m, n) upper triangular, so A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to the trailing rows of R.
        R[k:, :] -= (2.0 / vv) * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H on the trailing columns.
        Q[:, k:] -= (2.0 / vv) * np.outer(Q[:, k:] @ v, v)
        R[k, k] = alpha
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
