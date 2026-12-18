import math

import numpy as np


def givens_rotation(A):
    """Orthogonal reduction via Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    triangular matrix, such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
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
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T

    R = np.triu(R)
    return Q, R
