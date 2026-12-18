"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR factorization A = Q @ R via modified Gram-Schmidt.

    A must have at least as many rows as columns. Q is m x n with orthonormal
    columns (a column is zero when the corresponding column of A is linearly
    dependent on the previous ones), and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    eps = np.finfo(float).eps
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A

    for j in range(n):
        norm_vj = np.linalg.norm(V[:, j])
        R[j, j] = norm_vj
        if norm_vj > eps:
            Q[:, j] = V[:, j] / norm_vj
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
