"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition A = Q @ R using Givens rotations.

    Returns:
        (Q, R) where Q is an orthogonal m x m matrix, R is m x n upper
        triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    if m == 0 or n == 0:
        raise ValueError("matrix is empty")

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
            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0  # exact zero by construction
            # Q = Q @ G^T, updating columns i-1 and i.
            col_prev = Q[:, i - 1].copy()
            col_cur = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_cur
            Q[:, i] = -s * col_prev + c * col_cur

    R = np.triu(R)
    return Q, R
