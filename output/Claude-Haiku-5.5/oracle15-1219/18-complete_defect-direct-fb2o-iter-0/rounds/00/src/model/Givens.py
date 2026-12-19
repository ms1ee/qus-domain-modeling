"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition with Givens rotations.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Qt = np.eye(m)  # accumulates the rotations so that Qt @ A = R

    for j in range(min(m - 1, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            row1 = R[i - 1].copy()
            row2 = R[i].copy()
            R[i - 1] = c * row1 + s * row2
            R[i] = -s * row1 + c * row2
            R[i, j] = 0.0

            qrow1 = Qt[i - 1].copy()
            qrow2 = Qt[i].copy()
            Qt[i - 1] = c * qrow1 + s * qrow2
            Qt[i] = -s * qrow1 + c * qrow2

    Q = Qt.T
    return Q, R
