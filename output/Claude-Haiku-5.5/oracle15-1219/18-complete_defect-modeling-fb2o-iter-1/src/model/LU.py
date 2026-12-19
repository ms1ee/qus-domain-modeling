import numpy as np


def LU_factorization(A):
    """LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U.
    For an m x n input, L is m x k, U is k x n, P is m x m, k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, m))
    P = np.eye(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
        if U[j, j] != 0.0:
            L[j + 1:, j] = U[j + 1:, j] / U[j, j]
            U[j + 1:, :] -= np.outer(L[j + 1:, j], U[j, :])

    for i in range(k):
        L[i, i] = 1.0
    L = L[:, :k]
    U = np.triu(U[:k, :])
    return L, U, P
