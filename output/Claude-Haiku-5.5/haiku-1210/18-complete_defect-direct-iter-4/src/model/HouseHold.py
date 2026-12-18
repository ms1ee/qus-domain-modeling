"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_qr(A):
    """Full Householder QR: returns (Q, R) with Q square orthogonal and A = Q @ R."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -normx if x[0] >= 0 else normx
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv
        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R


def householder_reflection(A):
    """Compute the QR decomposition A = Q @ R via Householder reflections.

    Returns (Q, R) where Q is an m x m orthogonal matrix and R is m x n upper
    triangular.
    """
    return householder_qr(A)
