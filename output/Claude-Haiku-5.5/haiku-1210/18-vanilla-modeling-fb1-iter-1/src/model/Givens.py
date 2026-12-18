"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is orthogonal of shape (m, m) and R is upper
    trapezoidal of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0

            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    return Q, R
