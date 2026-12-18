"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_EPS = 1e-14


def givens_rotation(A):
    """Compute a full QR decomposition using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        # Zero out entries below the diagonal in column j, bottom to top,
        # rotating rows (i-1, i) each time.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = float(np.hypot(a, b))
            if r < _EPS:
                continue
            c = a / r
            s = b / r

            # Row rotation G = [[c, s], [-s, c]] applied to rows (i-1, i).
            row_top = R[i - 1, :].copy()
            row_bot = R[i, :].copy()
            R[i - 1, :] = c * row_top + s * row_bot
            R[i, :] = -s * row_top + c * row_bot
            R[i, j] = 0.0

            # Q <- Q G^T, updating columns (i-1, i).
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    R = np.triu(R)
    return Q, R
