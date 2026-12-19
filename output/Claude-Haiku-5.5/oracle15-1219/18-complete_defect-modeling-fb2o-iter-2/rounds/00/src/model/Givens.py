"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Factor A (m x n) as A = Q @ R using Givens rotations.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix")
    m, n = R.shape
    G = np.eye(m)  # accumulates the rotations so that G @ A_original = R

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0

            gtop = G[i - 1, :].copy()
            gbot = G[i, :].copy()
            G[i - 1, :] = c * gtop + s * gbot
            G[i, :] = -s * gtop + c * gbot

    Q = G.T
    return Q, R
