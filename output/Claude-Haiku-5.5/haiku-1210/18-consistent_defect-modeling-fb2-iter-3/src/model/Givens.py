"""Orthogonal reduction based on Givens rotations."""
import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R using Givens rotations.

    Q has shape (m, m) and is orthogonal; R has shape (m, n) and is upper triangular.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[j, i], :] = G @ R[[j, i], :]
            R[i, j] = 0.0
            Q[:, [j, i]] = Q[:, [j, i]] @ G.T

    return Q, R
