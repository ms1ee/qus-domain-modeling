"""QR decomposition based on Givens rotations."""
import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) with Q m x m orthogonal and R m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply G = [[c, s], [-s, c]] to rows j and i of R
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    R = np.triu(R)
    return Q, R
