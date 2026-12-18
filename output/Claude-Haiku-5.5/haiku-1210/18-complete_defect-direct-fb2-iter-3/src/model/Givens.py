"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2 or R.size == 0:
        raise ValueError("Givens QR requires a non-empty 2-D matrix.")

    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], j:] = G @ R[[i - 1, i], j:]
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T
            R[i, j] = 0.0

    return Q, R
