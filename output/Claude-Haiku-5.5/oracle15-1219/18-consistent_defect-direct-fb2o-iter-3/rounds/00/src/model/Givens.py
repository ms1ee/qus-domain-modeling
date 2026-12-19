"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is orthogonal (m x m) and R is upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Rotate rows i-1 and i of R so that R[i, j] becomes zero.
            row_a = R[i - 1, :].copy()
            row_b = R[i, :].copy()
            R[i - 1, :] = c * row_a + s * row_b
            R[i, :] = -s * row_a + c * row_b
            R[i, j] = 0.0

            # Accumulate Q = G1^T G2^T ... by rotating columns i-1 and i.
            col_a = Q[:, i - 1].copy()
            col_b = Q[:, i].copy()
            Q[:, i - 1] = c * col_a + s * col_b
            Q[:, i] = -s * col_a + c * col_b

    return Q, R
