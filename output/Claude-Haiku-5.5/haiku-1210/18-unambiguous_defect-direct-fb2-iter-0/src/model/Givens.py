"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition of A using Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper-triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Row rotation G = [[c, s], [-s, c]] on rows j and i.
            rj = R[j, :].copy()
            ri = R[i, :].copy()
            R[j, :] = c * rj + s * ri
            R[i, :] = -s * rj + c * ri
            R[i, j] = 0.0

            # Q = Q @ G^T on columns j and i.
            qj = Q[:, j].copy()
            qi = Q[:, i].copy()
            Q[:, j] = c * qj + s * qi
            Q[:, i] = -s * qj + c * qi

    return Q, R
