"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """
    Compute a reduced QR decomposition using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x k and R is k x n,
    k = min(m, n). Columns of Q that correspond to linearly dependent
    columns of A are set to zero.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Matrix must be two-dimensional.")

    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    V = A.copy()

    for j in range(k):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        for c in range(j + 1, n):
            R[j, c] = Q[:, j] @ V[:, c]
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
