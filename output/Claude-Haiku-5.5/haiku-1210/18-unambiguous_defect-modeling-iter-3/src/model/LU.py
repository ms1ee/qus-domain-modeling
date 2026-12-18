"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Return (L, U, P) with P @ A = L @ U.

    L is unit lower triangular, U is upper triangular, P is a permutation
    matrix. A must be square.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    n = A.shape[0]
    P = np.eye(n)
    L = np.eye(n)
    U = A

    for k in range(n):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k] = 0.0
            U[i, k + 1:] -= L[i, k] * U[k, k + 1:]

    return L, np.triu(U), P
