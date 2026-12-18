"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper triangular (m x n).

    Args:
        A: 2-D array-like of real numbers (m x n).

    Returns:
        (Q, R) such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * norm_x
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v /= norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H, acting on columns k..m-1.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
