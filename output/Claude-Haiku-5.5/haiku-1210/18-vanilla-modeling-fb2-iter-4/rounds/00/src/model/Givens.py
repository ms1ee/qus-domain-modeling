"""Orthogonal reduction based on Givens rotations: A = Q @ R."""

import math

import numpy as np


def _as_matrix(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("A must be a non-empty 2-D matrix")
    return arr


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R, Q m x m orthogonal, R m x n upper-trapezoidal."""
    A = _as_matrix(A)
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            idx = [i - 1, i]
            G = np.array([[c, s], [-s, c]])
            R[idx, :] = G @ R[idx, :]
            R[i, j] = 0.0

            M = np.array([[c, -s], [s, c]])
            Q[:, idx] = Q[:, idx] @ M
    return Q, R
