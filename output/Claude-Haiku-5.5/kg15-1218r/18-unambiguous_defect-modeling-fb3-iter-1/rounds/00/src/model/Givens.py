"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def _as_2d_float(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("Input must be a two-dimensional matrix.")
    return arr


def givens_rotation(A):
    """Compute the full QR factorization A = Q R using Givens rotations.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = _as_2d_float(A).copy()
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])

            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            R[i - 1, j] = r

            # Accumulate Q <- Q G^T on the affected columns.
            q1 = Q[:, i - 1].copy()
            q2 = Q[:, i].copy()
            Q[:, i - 1] = c * q1 + s * q2
            Q[:, i] = -s * q1 + c * q2

    return Q, R
