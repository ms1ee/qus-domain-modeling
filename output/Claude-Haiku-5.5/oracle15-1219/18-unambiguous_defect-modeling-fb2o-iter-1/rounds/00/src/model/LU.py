"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n matrix with k = min(m, n):
        L is m x k unit lower trapezoidal,
        U is k x n upper trapezoidal,
        P is m x m.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Choose pivot row with largest absolute value in column j.
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            if j > 0:
                L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        if A[j, j] != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / A[j, j]
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        # Entries below the pivot are eliminated; they are zero by construction.

    U = np.triu(A[:k, :])
    return L, U, P
