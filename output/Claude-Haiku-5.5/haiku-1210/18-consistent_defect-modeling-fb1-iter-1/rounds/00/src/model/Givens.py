"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal (m x n)."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("A must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row1 = R[i - 1, :].copy()
            row2 = R[i, :].copy()
            R[i - 1, :] = c * row1 + s * row2
            R[i, :] = -s * row1 + c * row2
            R[i, j] = 0.0

            q1 = Q[:, i - 1].copy()
            q2 = Q[:, i].copy()
            Q[:, i - 1] = c * q1 + s * q2
            Q[:, i] = -s * q1 + c * q2

    return Q, np.triu(R)
