"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR factorization A = Q @ R with Givens rotations.

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Apply G = [[c, s], [-s, c]] to rows i-1 and i of R.
            r1 = R[i - 1, :].copy()
            r2 = R[i, :].copy()
            R[i - 1, :] = c * r1 + s * r2
            R[i, :] = -s * r1 + c * r2
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns i-1 and i.
            q1 = Q[:, i - 1].copy()
            q2 = Q[:, i].copy()
            Q[:, i - 1] = c * q1 + s * q2
            Q[:, i] = -s * q1 + c * q2

    R = np.triu(R)
    return Q, R
