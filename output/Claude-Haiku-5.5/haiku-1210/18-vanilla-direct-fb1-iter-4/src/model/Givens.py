"""Orthogonal reduction via Givens rotations: A = Q @ R."""
import math

import numpy as np


def givens_rotation(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Qt = np.eye(m)  # accumulates G_total, so that Qt @ A = R

    for j in range(min(m - 1, n)):
        for i in range(j + 1, m):
            a = R[j, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            rj = R[j].copy()
            ri = R[i].copy()
            R[j] = c * rj + s * ri
            R[i] = -s * rj + c * ri
            R[i, j] = 0.0

            tj = Qt[j].copy()
            ti = Qt[i].copy()
            Qt[j] = c * tj + s * ti
            Qt[i] = -s * tj + c * ti

    Q = Qt.T.copy()
    R = np.triu(R)
    return Q, R
