"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper trapezoidal, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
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

            row_up = R[i - 1, :].copy()
            row_dn = R[i, :].copy()
            R[i - 1, :] = c * row_up + s * row_dn
            R[i, :] = -s * row_up + c * row_dn
            R[i, j] = 0.0

            col_up = Q[:, i - 1].copy()
            col_dn = Q[:, i].copy()
            Q[:, i - 1] = c * col_up + s * col_dn
            Q[:, i] = -s * col_up + c * col_dn

    R = np.triu(R)
    return Q, R
