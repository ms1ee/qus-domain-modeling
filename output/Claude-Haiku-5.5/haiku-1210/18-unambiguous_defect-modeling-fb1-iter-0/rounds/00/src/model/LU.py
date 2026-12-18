"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n matrix, L has shape m x min(m, n) (unit lower triangular)
    and U has shape min(m, n) x n (upper triangular).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = U.shape
    k = min(m, n)
    L = np.zeros((m, m), dtype=float)
    P = np.eye(m, dtype=float)

    for j in range(k):
        # Partial pivoting: choose the row with the largest magnitude in column j
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        if U[j, j] != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / U[j, j]
                U[i, :] -= L[i, j] * U[j, :]
                U[i, j] = 0.0
        # A zero pivot means the column is already eliminated; L entries stay zero.

    return L[:, :k], np.triu(U[:k, :]), P
