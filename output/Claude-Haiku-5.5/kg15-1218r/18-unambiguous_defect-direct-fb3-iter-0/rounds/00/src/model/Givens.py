"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Full QR decomposition via Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular (upper trapezoidal).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        # Zero out entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])

            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.T

    return Q, np.triu(R)
