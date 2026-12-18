"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns Q (m x m, orthogonal) and R (m x n, upper trapezoidal).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            p = i - 1
            a = R[p, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Row rotation G = [[c, s], [-s, c]] on rows (p, i).
            rp = R[p, :].copy()
            ri = R[i, :].copy()
            R[p, :] = c * rp + s * ri
            R[i, :] = -s * rp + c * ri
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T.
            qp = Q[:, p].copy()
            qi = Q[:, i].copy()
            Q[:, p] = c * qp + s * qi
            Q[:, i] = -s * qp + c * qi

    R = np.triu(R)
    return Q, R
