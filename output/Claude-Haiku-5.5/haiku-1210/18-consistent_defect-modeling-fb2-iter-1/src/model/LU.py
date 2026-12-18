"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is an m x m
    permutation matrix, L is m x k unit lower-triangular and U is k x n
    upper-triangular, with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k), dtype=float)
    P = np.eye(m, dtype=float)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        pivot = j + int(np.argmax(np.abs(U[j:, j])))
        if pivot != j:
            U[[j, pivot], :] = U[[pivot, j], :]
            P[[j, pivot], :] = P[[pivot, j], :]
            if j > 0:
                L[[j, pivot], :j] = L[[pivot, j], :j]

        L[j, j] = 1.0
        if U[j, j] != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / U[j, j]
                U[i, j:] -= L[i, j] * U[j, j:]
                U[i, j] = 0.0

    return L, U[:k, :], P
