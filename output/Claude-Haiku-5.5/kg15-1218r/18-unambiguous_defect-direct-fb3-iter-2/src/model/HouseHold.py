"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR factorization A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like, m x n matrix

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x < eps:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] = v[0] - alpha
        norm_v = np.linalg.norm(v)
        if norm_v < eps:
            continue
        v = v / norm_v

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] = R[k:, :] - 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H, acting on columns k..m-1
        Q[:, k:] = Q[:, k:] - 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
