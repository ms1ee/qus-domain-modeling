"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) such that A = Q @ R.

    Args:
        A: array-like matrix of shape (m, n).

    Returns:
        Q: orthogonal numpy array of shape (m, m).
        R: upper trapezoidal numpy array of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a two-dimensional matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        # Zero the entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Apply G = [[c, s], [-s, c]] on rows j and i of R.
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns j and i.
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
