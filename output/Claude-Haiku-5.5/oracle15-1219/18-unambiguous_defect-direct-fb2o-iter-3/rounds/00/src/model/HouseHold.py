"""Orthogonal reduction based on Householder reflections."""

import numpy as np

EPS = 1e-12


def householder_reflection(A):
    """Compute A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is an m x m orthogonal matrix and R is an
    m x n upper triangular (upper trapezoidal) matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < EPS:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v < EPS:
            continue
        v /= norm_v
        # Apply H = I - 2 v v^T from the left to R, and accumulate Q = Q @ H.
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
