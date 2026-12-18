"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """
    Compute the LU factorization with partial pivoting of a matrix A.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - P is a permutation matrix (m x m),
      - L is unit lower triangular (m x k),
      - U is upper triangular (k x n),
      - k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the row with the largest absolute value in column j.
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        pivot = A[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / pivot
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        else:
            L[j + 1:, j] = 0.0

        L[j, j] = 1.0

    U = np.triu(A[:k, :])
    return L, U, P
