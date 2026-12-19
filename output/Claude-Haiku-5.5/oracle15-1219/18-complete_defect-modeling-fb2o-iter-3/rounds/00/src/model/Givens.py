"""Orthogonal reduction based on Givens rotations: A = Q @ R."""

import numpy as np

_TOL = 1e-14


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) < _TOL:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Rotate rows i-1 and i: [c s; -s c]
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns i-1 and i.
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    return Q, R
