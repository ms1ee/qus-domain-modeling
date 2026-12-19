"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_EPS = 1e-12


def givens_rotation(A):
    """
    Compute a full QR decomposition using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Matrix must be two-dimensional.")

    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) < _EPS:
                R[i, j] = 0.0
                continue
            a = R[j, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    R = np.triu(R)
    return Q, R
