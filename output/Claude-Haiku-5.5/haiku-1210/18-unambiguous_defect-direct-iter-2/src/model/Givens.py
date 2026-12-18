"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like, matrix (m x n)

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation requires a 2-D matrix")

    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        # Zero entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            row_a = R[i - 1, :].copy()
            row_b = R[i, :].copy()
            R[i - 1, :] = c * row_a + s * row_b
            R[i, :] = -s * row_a + c * row_b
            R[i, j] = 0.0

            col_a = Q[:, i - 1].copy()
            col_b = Q[:, i].copy()
            Q[:, i - 1] = c * col_a + s * col_b
            Q[:, i] = -s * col_a + c * col_b

    return Q, R
