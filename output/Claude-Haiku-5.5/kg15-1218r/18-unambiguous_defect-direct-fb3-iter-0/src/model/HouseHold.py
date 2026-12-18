"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Full QR decomposition via Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular (upper trapezoidal).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        tail_norm = float(np.linalg.norm(x[1:]))
        if tail_norm == 0.0:
            # Column already upper triangular below the diagonal.
            continue
        x_norm = float(np.linalg.norm(x))
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * x_norm

        v = x.copy()
        v[0] -= alpha
        v /= np.linalg.norm(v)

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Q <- Q H (H is symmetric)
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R)
