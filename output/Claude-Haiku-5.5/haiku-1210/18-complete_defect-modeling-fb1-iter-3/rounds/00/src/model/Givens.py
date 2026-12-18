"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR factorization A = Q @ R using Givens rotations.

    Q is m x m orthogonal and R is m x n upper triangular.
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
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            r0 = R[i - 1, :].copy()
            r1 = R[i, :].copy()
            R[i - 1, :] = c * r0 + s * r1
            R[i, :] = -s * r0 + c * r1
            R[i, j] = 0.0

            q0 = Q[:, i - 1].copy()
            q1 = Q[:, i].copy()
            Q[:, i - 1] = c * q0 + s * q1
            Q[:, i] = -s * q0 + c * q1

    R = np.triu(R)
    return Q, R
