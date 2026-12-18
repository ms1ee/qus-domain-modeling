"""QR decomposition based on the modified Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x n and R is n x n upper
    triangular. A column whose residual norm is numerically zero (linearly
    dependent column) yields a zero column in Q.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    eps = np.finfo(float).eps * max(m, n) * (np.max(np.abs(A)) if A.size else 0.0)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        R[j, j] = norm_v
        if norm_v > eps and norm_v > 0.0:
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
    return Q, R
