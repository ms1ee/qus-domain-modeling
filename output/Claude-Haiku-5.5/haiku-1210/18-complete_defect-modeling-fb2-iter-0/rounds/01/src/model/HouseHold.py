"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a QR factorization A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is an m x m orthogonal matrix and R is an m x n
    upper triangular matrix, so that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-dimensional matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv < 1e-15:
            continue
        v = v / nv

        # R <- H R, with H = I - 2 v v^T acting on rows k:
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
