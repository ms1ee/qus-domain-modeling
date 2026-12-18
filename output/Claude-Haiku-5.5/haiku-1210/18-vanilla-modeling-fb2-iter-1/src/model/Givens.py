"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is an m x m orthogonal matrix and R is an m x n upper triangular matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("A must be a two-dimensional matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m, dtype=float)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Apply rotation G = [[c, s], [-s, c]] to rows i-1 and i of R.
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0

            # Accumulate Q = Q @ G^T on columns i-1 and i.
            col_top = Q[:, i - 1].copy()
            col_bot = Q[:, i].copy()
            Q[:, i - 1] = c * col_top + s * col_bot
            Q[:, i] = -s * col_top + c * col_bot

    return Q, R
