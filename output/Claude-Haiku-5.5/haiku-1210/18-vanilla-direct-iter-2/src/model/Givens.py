"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R using Givens rotations.

    Returns:
        Q: (m, m) orthogonal
        R: (m, n) upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation G = [[c, s], [-s, c]] applied to rows (i-1, i)
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0

            # Q <- Q G^T on columns (i-1, i)
            col_top = Q[:, i - 1].copy()
            col_bot = Q[:, i].copy()
            Q[:, i - 1] = c * col_top + s * col_bot
            Q[:, i] = -s * col_top + c * col_bot

    R = np.triu(R)
    return Q, R
