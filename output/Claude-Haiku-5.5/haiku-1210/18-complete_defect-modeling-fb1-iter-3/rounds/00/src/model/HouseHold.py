"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_TINY = 1e-300


def _householder_vector(x):
    """Return the unit Householder vector mapping x onto a multiple of e1,
    or None if no reflection is needed."""
    norm_x = np.linalg.norm(x)
    if norm_x <= _TINY:
        return None
    alpha = -norm_x if x[0] >= 0 else norm_x
    v = np.array(x, dtype=float, copy=True)
    v[0] -= alpha
    norm_v = np.linalg.norm(v)
    if norm_v <= _TINY:
        return None
    return v / norm_v


def householder_step(R, Q, k):
    """Apply the k-th Householder reflection in place.

    R <- H @ R (acting on rows k: of R) and Q <- Q @ H, so that the
    invariant A = Q @ R is maintained.
    """
    v = _householder_vector(R[k:, k])
    if v is None:
        return
    R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
    Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)


def householder_reflection(A):
    """Compute the full QR factorization A = Q @ R using Householder reflections.

    Q is m x m orthogonal and R is m x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape
    Q = np.eye(m)
    R = A
    for k in range(min(m - 1, n)):
        householder_step(R, Q, k)
    R = np.triu(R)
    return Q, R
