"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is an orthogonal m x m matrix and R is an upper triangular m x n matrix.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] = x[0] - alpha
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v

        # R <- H R, where H = I - 2 v v^T acts on rows k..m-1.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
