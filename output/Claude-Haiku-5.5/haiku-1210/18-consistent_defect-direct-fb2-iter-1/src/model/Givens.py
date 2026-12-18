"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper triangular (m x n).

    Args:
        A: 2-D array-like of real numbers (m x n).

    Returns:
        (Q, R) such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G = [[c, s], [-s, c]] to rows i-1 and i of R.
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns i-1 and i.
            col_top = Q[:, i - 1].copy()
            col_bot = Q[:, i].copy()
            Q[:, i - 1] = c * col_top + s * col_bot
            Q[:, i] = -s * col_top + c * col_bot

    R = np.triu(R)
    return Q, R
