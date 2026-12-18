"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_qr(A):
    """Full Householder QR: returns (Q, R) with A = Q @ R.

    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x
        v[0] -= alpha
        vv = v @ v
        if vv == 0.0:
            continue

        # R <- H R, where H = I - 2 v v^T / (v^T v)
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :]) / vv
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v) / vv

        R[k + 1:, k] = 0.0

    return Q, R


def householder_reflection(A):
    """Orthogonal reduction via Householder reflections.

    Returns (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper triangular.
    """
    return householder_qr(A)
