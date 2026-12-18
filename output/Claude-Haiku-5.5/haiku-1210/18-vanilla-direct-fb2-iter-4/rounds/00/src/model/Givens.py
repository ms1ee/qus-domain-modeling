"""Orthogonal reduction via Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns Q (m x m, orthogonal) and R (m x n, upper triangular).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T
            R[i, j] = 0.0

    return Q, R
