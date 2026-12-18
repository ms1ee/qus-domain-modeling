"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R using Givens rotations.

    Q is m x m orthogonal and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Row rotation G applied to rows j and i of R
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T, acting on columns j and i
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    R = np.triu(R)
    return Q, R
