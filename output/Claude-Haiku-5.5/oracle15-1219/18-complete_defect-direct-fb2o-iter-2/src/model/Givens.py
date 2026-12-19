"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper trapezoidal, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        # Zero entries below the diagonal in column j, bottom-up.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row_prev = R[i - 1, :].copy()
            row_cur = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_cur
            R[i, :] = -s * row_prev + c * row_cur
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T so that A = Q @ R is preserved.
            q_prev = Q[:, i - 1].copy()
            q_cur = Q[:, i].copy()
            Q[:, i - 1] = c * q_prev + s * q_cur
            Q[:, i] = -s * q_prev + c * q_cur

    return Q, R
