"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and R is m x n upper
    trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation G = [[c, s], [-s, c]] applied to rows i-1 and i
            top = R[i - 1, :].copy()
            bottom = R[i, :].copy()
            R[i - 1, :] = c * top + s * bottom
            R[i, :] = -s * top + c * bottom
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns i-1 and i
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    return Q, R
