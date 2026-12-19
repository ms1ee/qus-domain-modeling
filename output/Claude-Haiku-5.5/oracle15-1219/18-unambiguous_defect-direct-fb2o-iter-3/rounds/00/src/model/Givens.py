"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is an m x m orthogonal matrix and R is an
    m x n upper triangular (upper trapezoidal) matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        # Zero out entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation G = [[c, s], [-s, c]] applied to rows i-1 and i of R.
            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0
            # Q = Q @ G^T
            q_prev = Q[:, i - 1].copy()
            q_cur = Q[:, i].copy()
            Q[:, i - 1] = c * q_prev + s * q_cur
            Q[:, i] = -s * q_prev + c * q_cur

    R = np.triu(R)
    return Q, R
