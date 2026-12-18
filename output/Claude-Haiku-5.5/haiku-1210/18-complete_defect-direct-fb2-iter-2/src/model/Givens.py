"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper triangular (m x n)."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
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

    return Q, R
