"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - P is an m x m permutation matrix,
      - L is an m x k unit lower-triangular matrix (k = min(m, n)),
      - U is a k x n upper-triangular matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the largest absolute value in column j
        pivot_row = j + int(np.argmax(np.abs(A[j:, j])))
        if pivot_row != j:
            A[[j, pivot_row], :] = A[[pivot_row, j], :]
            P[[j, pivot_row], :] = P[[pivot_row, j], :]
            L[[j, pivot_row], :j] = L[[pivot_row, j], :j]

        L[j, j] = 1.0
        if A[j, j] != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / A[j, j]
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        else:
            L[j + 1:, j] = 0.0

    U = np.triu(A[:k, :])
    return L, U, P
