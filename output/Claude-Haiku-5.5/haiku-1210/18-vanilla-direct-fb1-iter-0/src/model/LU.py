"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix. For an m x n input with k = min(m, n), L is m x k with unit
    diagonal (lower triangular) and U is k x n (upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Choose the largest pivot in column j at or below the diagonal.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                factor = U[i, j] / pivot
                L[i, j] = factor
                U[i, :] -= factor * U[j, :]
                U[i, j] = 0.0

    U = U[:k, :]
    P = np.eye(m)[perm]
    return L, U, P
