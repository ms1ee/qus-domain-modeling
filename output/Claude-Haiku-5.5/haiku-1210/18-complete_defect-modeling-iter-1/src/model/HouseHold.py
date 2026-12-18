"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR factorization of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, Q orthogonal m x m and R m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        x = R[j:, j].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows j..m-1
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        # Q <- Q H
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)

        R[j + 1:, j] = 0.0

    return Q, R
