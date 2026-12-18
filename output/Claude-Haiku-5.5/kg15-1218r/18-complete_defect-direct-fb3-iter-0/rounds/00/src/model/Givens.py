"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns (Q, R) where Q is orthogonal of shape (m, m) and R is upper
    trapezoidal of shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Apply G = [[c, s], [-s, c]] to rows j and i of R
            rj = R[j, :].copy()
            ri = R[i, :].copy()
            R[j, :] = c * rj + s * ri
            R[i, :] = -s * rj + c * ri
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns j and i
            qj = Q[:, j].copy()
            qi = Q[:, i].copy()
            Q[:, j] = c * qj + s * qi
            Q[:, i] = -s * qj + c * qi

    R = np.triu(R)
    return Q, R
