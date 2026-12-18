"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def _householder_vector(x):
    """Return the unit Householder vector v mapping x to alpha * e1, or None if no reflection is needed."""
    x = np.asarray(x, dtype=float)
    norm_x = np.linalg.norm(x)
    if norm_x == 0.0:
        return None
    sign = 1.0 if x[0] >= 0 else -1.0
    alpha = -sign * norm_x
    v = x.copy()
    v[0] -= alpha
    norm_v = np.linalg.norm(v)
    if norm_v == 0.0:
        return None
    return v / norm_v


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R.

    Q is orthogonal (m x m) and R is upper triangular (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        v = _householder_vector(R[k:, k])
        if v is None:
            continue
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
