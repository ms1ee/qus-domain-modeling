"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            row1 = R[i - 1, :].copy()
            row2 = R[i, :].copy()
            R[i - 1, :] = c * row1 + s * row2
            R[i, :] = -s * row1 + c * row2
            R[i, j] = 0.0
            col1 = Q[:, i - 1].copy()
            col2 = Q[:, i].copy()
            Q[:, i - 1] = c * col1 + s * col2
            Q[:, i] = -s * col1 + c * col2

    R = np.triu(R)
    return Q, R
