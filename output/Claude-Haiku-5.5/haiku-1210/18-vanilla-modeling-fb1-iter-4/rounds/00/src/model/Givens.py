"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    A has shape (m, n). Returns orthogonal Q with shape (m, m) and
    upper trapezoidal R with shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation acting on rows j and i:
            #   row_j <-  c*row_j + s*row_i
            #   row_i <- -s*row_j + c*row_i
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # A = G^T R, so Q accumulates as Q <- Q @ G^T on columns j and i.
            q_j = Q[:, j].copy()
            q_i = Q[:, i].copy()
            Q[:, j] = c * q_j + s * q_i
            Q[:, i] = -s * q_j + c * q_i

    return Q, R
