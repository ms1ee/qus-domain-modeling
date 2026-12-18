"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal (m x m) and
    R is upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for col in range(min(m, n)):
        for row in range(m - 1, col, -1):
            a = R[col, col]
            b = R[row, col]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            top = R[col, :].copy()
            bottom = R[row, :].copy()
            R[col, :] = c * top + s * bottom
            R[row, :] = -s * top + c * bottom
            R[row, col] = 0.0

            q_col = Q[:, col].copy()
            q_row = Q[:, row].copy()
            Q[:, col] = c * q_col + s * q_row
            Q[:, row] = -s * q_col + c * q_row

    return Q, R
