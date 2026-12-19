"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with A = Q @ R, Q of shape m x m orthogonal,
    and R of shape m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Rotation G acting on rows j and i: G @ R zeroes R[i, j].
            G = np.array([[c, s], [-s, c]])
            R[[j, i], :] = G @ R[[j, i], :]
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns j and i.
            qj = Q[:, j].copy()
            qi = Q[:, i].copy()
            Q[:, j] = c * qj + s * qi
            Q[:, i] = -s * qj + c * qi

    R = np.triu(R)
    return Q, R
