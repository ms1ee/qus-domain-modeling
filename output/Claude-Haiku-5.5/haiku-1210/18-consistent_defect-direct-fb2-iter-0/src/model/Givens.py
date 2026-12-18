"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A (m x n) using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    if m == 0 or n == 0:
        raise ValueError("matrix is empty")

    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            rows = [j, i]
            R[rows, :] = G @ R[rows, :]
            R[i, j] = 0.0
            Q[:, rows] = Q[:, rows] @ G.T

    return Q, R
