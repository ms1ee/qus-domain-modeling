"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q is (m, m) orthogonal, R is (m, n) upper triangular, A = Q @ R.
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
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            # Apply G = [[c, s], [-s, c]] to rows i-1 and i of R.
            top = R[i - 1, :].copy()
            bot = R[i, :].copy()
            R[i - 1, :] = c * top + s * bot
            R[i, :] = -s * top + c * bot
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns i-1 and i.
            q_top = Q[:, i - 1].copy()
            q_bot = Q[:, i].copy()
            Q[:, i - 1] = c * q_top + s * q_bot
            Q[:, i] = -s * q_top + c * q_bot

    return Q, R
