"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns Q (m x m, orthogonal) and R (m x n, upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = A.shape

    Q = np.eye(m)
    R = A

    for j in range(min(m - 1, n)):
        # Zero out entries below the diagonal in column j, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r

            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0

            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb

    return Q, np.triu(R)
