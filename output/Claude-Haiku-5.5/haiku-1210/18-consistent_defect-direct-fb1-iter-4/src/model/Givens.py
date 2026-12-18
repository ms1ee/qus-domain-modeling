"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute a full QR factorization A = Q @ R using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal and R of shape (m, n)
    upper triangular, so A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            rows = [i - 1, i]
            R[rows, :] = G @ R[rows, :]
            R[i, j] = 0.0
            Q[:, rows] = Q[:, rows] @ G.T

    R = np.triu(R)
    return Q, R
