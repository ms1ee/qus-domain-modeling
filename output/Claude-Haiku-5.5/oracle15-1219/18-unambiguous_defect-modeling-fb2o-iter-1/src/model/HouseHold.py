"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR decomposition of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        nx = float(np.linalg.norm(x))
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to rows k: of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :]) / vv
        R[k + 1:, k] = 0.0
        # Accumulate Q = Q @ H on columns k: of Q.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v) / vv

    R = np.triu(R)
    return Q, R
