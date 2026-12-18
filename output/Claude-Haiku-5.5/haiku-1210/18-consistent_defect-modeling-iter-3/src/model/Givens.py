"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is an m x m orthogonal matrix and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Apply G = [[c, s], [-s, c]] to rows (i-1, i) of R.
            row1 = R[i - 1, :].copy()
            row2 = R[i, :].copy()
            R[i - 1, :] = c * row1 + s * row2
            R[i, :] = -s * row1 + c * row2
            R[i, j] = 0.0
            # Accumulate Q = G_1^T G_2^T ... by updating columns (i-1, i).
            col1 = Q[:, i - 1].copy()
            col2 = Q[:, i].copy()
            Q[:, i - 1] = c * col1 + s * col2
            Q[:, i] = -s * col1 + c * col2

    return Q, np.triu(R)
