"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, Q of shape m x m orthogonal,
    and R of shape m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vv = v @ v
        if vv == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to the trailing part of R.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:]) / vv
        # Accumulate Q = Q H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v) / vv
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
