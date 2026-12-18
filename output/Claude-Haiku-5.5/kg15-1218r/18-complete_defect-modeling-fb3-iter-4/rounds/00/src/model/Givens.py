"""Orthogonal reduction based on Givens rotations."""
import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q square orthogonal, R upper trapezoidal."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            row1 = R[i - 1, :].copy()
            row2 = R[i, :].copy()
            R[i - 1, :] = c * row1 + s * row2
            R[i, :] = -s * row1 + c * row2
            R[i, j] = 0.0
            col1 = Q[:, i - 1].copy()
            col2 = Q[:, i].copy()
            Q[:, i - 1] = c * col1 + s * col2
            Q[:, i] = -s * col1 + c * col2

    R = np.triu(R)
    return Q, R
