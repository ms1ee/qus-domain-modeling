"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_EPS = 1e-12


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            if abs(b) < _EPS or r < _EPS:
                continue
            c = a / r
            s = b / r
            # Apply rotation G to rows i-1 and i of R
            top = R[i - 1, j:].copy()
            bottom = R[i, j:].copy()
            R[i - 1, j:] = c * top + s * bottom
            R[i, j:] = -s * top + c * bottom
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns i-1 and i
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    return Q, R
