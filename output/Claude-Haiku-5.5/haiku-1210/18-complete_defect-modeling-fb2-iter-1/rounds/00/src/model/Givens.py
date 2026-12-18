"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Q is an orthogonal m x m matrix and R is an upper triangular m x n matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row_prev = R[i - 1].copy()
            row_curr = R[i].copy()
            R[i - 1] = c * row_prev + s * row_curr
            R[i] = -s * row_prev + c * row_curr
            R[i, j] = 0.0

            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    R = np.triu(R)
    return Q, R
