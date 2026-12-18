"""Orthogonal reduction based on Givens rotations."""
import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            top = R[i - 1, :].copy()
            bottom = R[i, :].copy()
            R[i - 1, :] = c * top + s * bottom
            R[i, :] = -s * top + c * bottom
            R[i, j] = 0.0
            q_top = Q[:, i - 1].copy()
            q_bottom = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bottom
            Q[:, i] = -s * q_top + c * q_bottom

    return Q, np.triu(R)
