"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition using Givens rotations.

    Returns (Q, R) with A = Q @ R, Q orthogonal of shape m x m and
    R upper-trapezoidal of shape m x n.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G = [[c, s], [-s, c]] to rows (i-1, i).
            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0
            # Accumulate Q = G1^T G2^T ... applied to columns (i-1, i).
            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb

    return Q, R
