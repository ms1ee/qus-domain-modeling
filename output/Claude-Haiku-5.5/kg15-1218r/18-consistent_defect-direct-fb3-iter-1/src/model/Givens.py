import math

import numpy as np


def givens_rotation(A):
    """
    Orthogonal reduction via Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    trapezoidal matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        # Zero out entries below the diagonal in column j, bottom to top
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Row rotation G = [[c, s], [-s, c]] on rows (i-1, i)
            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0

            # Accumulate Q = Q @ G^T on columns (i-1, i)
            col_prev = Q[:, i - 1].copy()
            col_cur = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_cur
            Q[:, i] = -s * col_prev + c * col_cur

    R = np.triu(R)
    return Q, R
