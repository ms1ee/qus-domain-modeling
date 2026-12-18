"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """
    Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with Q an m x m orthogonal matrix, R an m x n upper
    trapezoidal matrix, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]], dtype=float)
            # Rotate rows i-1 and i of R so that R[i, j] becomes zero.
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            # Accumulate Q so that A = Q @ R still holds.
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T

    return Q, R
