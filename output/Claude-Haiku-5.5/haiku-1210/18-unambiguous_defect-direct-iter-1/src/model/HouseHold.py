"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R via Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q is (m, m) orthogonal, R is (m, n) upper trapezoidal,
        such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")

    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        alpha = -np.sign(x[0]) * normx if x[0] != 0.0 else -normx
        v = x.copy()
        v[0] -= alpha
        vn = v @ v
        if vn == 0.0:
            continue
        w = 2.0 * v / vn
        # Apply H = I - 2 v v^T / (v^T v) to R from the left.
        R[k:, k:] -= np.outer(w, v @ R[k:, k:])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= np.outer(Q[:, k:] @ v, w)

    R = np.triu(R)
    return Q, R
