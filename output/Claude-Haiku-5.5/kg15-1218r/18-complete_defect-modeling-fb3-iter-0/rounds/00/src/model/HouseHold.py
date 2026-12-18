"""Orthogonal reduction based on Householder reflections.

Returns a full orthogonal Q (m x m) and an upper trapezoidal R (m x n)
such that A = Q @ R.
"""

import numpy as np

_EPS = 1e-12


def _householder_vector(x):
    """Return the normalized Householder vector v for x, or None if not needed."""
    norm_x = np.linalg.norm(x)
    if norm_x < _EPS:
        return None
    sign = 1.0 if x[0] >= 0 else -1.0
    alpha = -sign * norm_x
    v = x.copy()
    v[0] -= alpha
    norm_v = np.linalg.norm(v)
    if norm_v < _EPS:
        return None
    return v / norm_v


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R using Householder reflections."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(m - 1, n) if m > 1 else 0):
        v = _householder_vector(R[k:, k])
        if v is None:
            continue
        # R <- H R, where H = I - 2 v v^T acts on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    # Clean numerical noise below the diagonal.
    R = np.triu(R)
    return Q, R
