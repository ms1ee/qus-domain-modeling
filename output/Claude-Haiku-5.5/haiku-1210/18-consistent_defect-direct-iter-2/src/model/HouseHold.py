"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-12


def householder_reflection(A):
    """Compute A = Q @ R with Householder reflections.

    Returns the full orthogonal Q (m x m) and upper triangular R (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v < _EPS:
            continue
        v /= norm_v
        # R <- H R, where H = I - 2 v v^T acts on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H (H is symmetric)
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    if m > 0 and n > 0:
        R[np.tril_indices(m, -1, min(m, n))] = 0.0
    R[np.abs(R) < _EPS] = 0.0
    return Q, R
