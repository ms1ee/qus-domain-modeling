"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n input, L is m x k, U is k x n and P is m x m, with k = min(m, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    P = np.eye(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) < 1e-14:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            U[j + 1:, j] = 0.0
            continue

        for i in range(j + 1, m):
            L[i, j] = U[i, j] / pivot
            U[i, :] -= L[i, j] * U[j, :]
        U[j + 1:, j] = 0.0

    return L, U[:k, :], P
