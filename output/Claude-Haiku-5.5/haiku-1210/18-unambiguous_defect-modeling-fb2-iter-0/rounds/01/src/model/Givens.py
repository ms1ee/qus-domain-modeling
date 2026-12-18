"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np

_EPS = 1e-14


def givens_rotation(A):
    """Compute a full QR decomposition A = Q @ R using Givens rotations.

    Q is m x m orthogonal and R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) < _EPS:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0

            q_prev = Q[:, i - 1].copy()
            q_cur = Q[:, i].copy()
            Q[:, i - 1] = c * q_prev + s * q_cur
            Q[:, i] = -s * q_prev + c * q_cur

    R = np.triu(R)
    return Q, R
