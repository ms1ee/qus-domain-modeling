"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper-triangular (m x n)."""
    R = np.array(A, dtype=float, copy=True)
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
            top = c * R[i - 1, :] + s * R[i, :]
            bottom = -s * R[i - 1, :] + c * R[i, :]
            R[i - 1, :] = top
            R[i, :] = bottom
            R[i, j] = 0.0

            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    R = np.triu(R)
    return Q, R
