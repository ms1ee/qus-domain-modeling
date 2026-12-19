"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the QR factorization A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G to rows i-1 and i of R
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns i-1 and i
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot
    return Q, R
