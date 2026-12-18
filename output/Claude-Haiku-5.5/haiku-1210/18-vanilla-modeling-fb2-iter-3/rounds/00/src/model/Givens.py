"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R with Q m x m orthogonal and R m x n upper-triangular."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for c in range(min(m, n)):
        for r in range(m - 1, c, -1):
            b = R[r, c]
            if b == 0.0:
                continue
            a = R[c, c]
            h = math.hypot(a, b)
            cs = a / h
            sn = b / h
            row_c = R[c, :].copy()
            row_r = R[r, :].copy()
            R[c, :] = cs * row_c + sn * row_r
            R[r, :] = -sn * row_c + cs * row_r
            R[r, c] = 0.0
            col_c = Q[:, c].copy()
            col_r = Q[:, r].copy()
            Q[:, c] = cs * col_c + sn * col_r
            Q[:, r] = -sn * col_c + cs * col_r

    R = np.triu(R)
    return Q, R
