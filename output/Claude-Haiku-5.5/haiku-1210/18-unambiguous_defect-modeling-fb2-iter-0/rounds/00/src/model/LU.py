"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-14


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n input, L is m x k, U is k x n and P is m x m, with k = min(m, n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = U.shape
    k = min(m, n)
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) > _EPS:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / pivot
                U[i, j:] -= L[i, j] * U[j, j:]
                U[i, j] = 0.0

    U_out = np.triu(U[:k, :])
    P = np.eye(m)[perm]
    return L, U_out, P
