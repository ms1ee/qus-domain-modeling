"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, using Givens rotations.

    Q is m x m orthogonal, R is m x n upper trapezoidal.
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
            row_prev = R[i - 1, :].copy()
            row_curr = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_curr
            R[i, :] = -s * row_prev + c * row_curr
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T.
            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    return Q, R
