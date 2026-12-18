"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q orthogonal of shape (m, m), R upper triangular of shape (m, n)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation requires a two-dimensional matrix")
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

            # Rotate rows i-1 and i so that R[i, j] becomes zero.
            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T
            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb

    return Q, R
