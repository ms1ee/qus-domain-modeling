"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal of shape (m, m)
    and R is upper triangular of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            top = R[i - 1, :].copy()
            bottom = R[i, :].copy()
            R[i - 1, :] = c * top + s * bottom
            R[i, :] = -s * top + c * bottom
            R[i, j] = 0.0

            q_top = Q[:, i - 1].copy()
            q_bottom = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bottom
            Q[:, i] = -s * q_top + c * q_bottom

    R = np.triu(R)
    return Q, R
