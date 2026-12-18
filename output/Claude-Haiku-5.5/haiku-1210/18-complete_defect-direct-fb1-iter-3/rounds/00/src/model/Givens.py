"""Orthogonal reduction via Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R with Givens rotations.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Qt = np.eye(m)  # accumulates G_k ... G_1 so that Qt @ A = R

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            top_R = R[i - 1, :].copy()
            bot_R = R[i, :].copy()
            R[i - 1, :] = c * top_R + s * bot_R
            R[i, :] = -s * top_R + c * bot_R
            R[i, j] = 0.0

            top_Q = Qt[i - 1, :].copy()
            bot_Q = Qt[i, :].copy()
            Qt[i - 1, :] = c * top_Q + s * bot_Q
            Qt[i, :] = -s * top_Q + c * bot_Q

    Q = Qt.T.copy()
    R = np.triu(R)
    return Q, R
