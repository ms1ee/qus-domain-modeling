"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute a full QR factorization A = Q @ R using Givens rotations.

    Q is m x m orthogonal and R is m x n upper-trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a two-dimensional matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(n):
        # Zero out entries below the diagonal of column j, bottom-up.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]], dtype=float)
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T

    return Q, R
