"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) with Q orthogonal of shape (m, m) and R upper trapezoidal
    of shape (m, n).
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            if R[i, j] == 0:
                continue
            r = math.hypot(R[j, j], R[i, j])
            c = R[j, j] / r
            s = R[i, j] / r

            # Rotate rows j and i of R so that R[i, j] becomes zero.
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            # Accumulate Q = G_1^T G_2^T ... by mixing columns j and i.
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
