"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR decomposition with Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v = v / norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R[np.abs(R) < 1e-15] = 0.0
    # Ensure strict zeros below the diagonal
    for j in range(n):
        for i in range(j + 1, m):
            R[i, j] = 0.0
    return Q, R
