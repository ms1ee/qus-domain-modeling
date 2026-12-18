"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q R using Givens rotations.

    Args:
        A: numpy float array of shape (m, n).

    Returns:
        (Q, R): Q of shape (m, m) orthogonal, R of shape (m, n) upper
        trapezoidal, such that A = Q @ R.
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
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Row rotation on R: rows i-1 and i.
            row_prev = R[i - 1, :].copy()
            row_curr = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_curr
            R[i, :] = -s * row_prev + c * row_curr
            R[i, j] = 0.0

            # Accumulate Q = Q G^T on columns i-1 and i.
            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    return Q, R
