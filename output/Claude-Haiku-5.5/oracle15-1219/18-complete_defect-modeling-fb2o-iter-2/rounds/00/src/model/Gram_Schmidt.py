"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


_EPS = 1e-12


def gram_schmidt(A):
    """Factor A (m x n, m >= n) as A = Q @ R.

    Returns:
        (Q, R): Q is m x n with orthonormal columns (zero columns for
        linearly dependent input), R is n x n upper triangular.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix")
    m, n = V.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
