"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is orthogonal (m x m) and R is upper triangular (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation applied to rows i-1 and i of R: G = [[c, s], [-s, c]]
            top = R[i - 1, :].copy()
            bottom = R[i, :].copy()
            R[i - 1, :] = c * top + s * bottom
            R[i, :] = -s * top + c * bottom
            R[i, j] = 0.0
            # Accumulate Q <- Q @ G^T on columns i-1 and i
            q0 = Q[:, i - 1].copy()
            q1 = Q[:, i].copy()
            Q[:, i - 1] = c * q0 + s * q1
            Q[:, i] = -s * q0 + c * q1

    return Q, np.triu(R)
