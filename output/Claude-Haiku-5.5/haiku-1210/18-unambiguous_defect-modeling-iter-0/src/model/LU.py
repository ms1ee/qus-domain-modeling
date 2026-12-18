"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    P is a permutation matrix. Works for rectangular matrices:
    L is m x k, U is k x n, with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A
    L = np.zeros((m, m))
    perm = np.arange(m)

    for j in range(k):
        L[j, j] = 1.0
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = U[j + 1:, j] / pivot
            U[j + 1:, j:] -= np.outer(L[j + 1:, j], U[j, j:])
        U[j + 1:, j] = 0.0

    P = np.zeros((m, m))
    P[np.arange(m), perm] = 1.0
    return L[:, :k], U[:k, :], P
