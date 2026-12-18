"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            top = R[i - 1, j:].copy()
            bot = R[i, j:].copy()
            R[i - 1, j:] = c * top + s * bot
            R[i, j:] = -s * top + c * bot
            R[i, j] = 0.0

            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb
    return Q, R
