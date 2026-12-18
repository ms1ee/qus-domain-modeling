"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return the reduced QR factorization (Q, R) of A with A = Q @ R.

    A must have full row count >= column count (m >= n). Q is m x n with
    orthonormal columns and R is n x n upper triangular. A column that is
    (numerically) linearly dependent yields a zero column in Q and a zero
    diagonal entry in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("gram_schmidt requires rows >= columns")
    eps = 1e-12
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        R[j, j] = np.linalg.norm(v)
        if R[j, j] > eps:
            Q[:, j] = v / R[j, j]

    return Q, R
