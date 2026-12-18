"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_qr(A, pivot=False):
    """Householder QR factorisation.

    Returns (Q, R, perm) with A[:, perm] = Q @ R when pivot is True,
    and perm = arange(n) when pivot is False (so A = Q @ R).
    Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)
    perm = np.arange(n)

    for k in range(min(n, m - 1)):
        if pivot:
            norms = np.sum(R[k:, k:] ** 2, axis=0)
            p = k + int(np.argmax(norms))
            if p != k:
                R[:, [k, p]] = R[:, [p, k]]
                perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        R[k:, k:] -= (2.0 / vv) * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= (2.0 / vv) * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R), perm


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R; Q is m x m orthogonal, R is m x n upper triangular."""
    Q, R, _ = householder_qr(A, pivot=False)
    return Q, R
