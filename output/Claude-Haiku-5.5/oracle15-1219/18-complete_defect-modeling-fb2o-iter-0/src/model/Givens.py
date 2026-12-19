"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition using Givens rotations.

    For an m x n matrix A, returns (Q, R) with Q m x m orthogonal,
    R m x n upper-triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Row rotation G = [[c, s], [-s, c]] on rows (i-1, i).
            top = R[i - 1, :].copy()
            bottom = R[i, :].copy()
            R[i - 1, :] = c * top + s * bottom
            R[i, :] = -s * top + c * bottom
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T.
            q_prev = Q[:, i - 1].copy()
            q_curr = Q[:, i].copy()
            Q[:, i - 1] = c * q_prev + s * q_curr
            Q[:, i] = -s * q_prev + c * q_curr

    return Q, R
