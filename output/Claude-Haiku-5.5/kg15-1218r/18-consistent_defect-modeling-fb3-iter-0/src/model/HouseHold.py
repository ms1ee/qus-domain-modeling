"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-12


def householder_reflection(A):
    """Compute A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m)  orthogonal
    R : ndarray, shape (m, n)  upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m, n)):
        x = R[k:, k]
        sigma = np.linalg.norm(x)
        if sigma <= _EPS:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * sigma
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv <= _EPS:
            continue
        v /= nv

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
