import numpy as np

EPS = 1e-12


def LU_factorization(A):
    """
    LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U.
    L is m x k, U is k x n, P is m x m, where k = min(m, n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = U.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
        L[j, j] = 1.0
        if abs(U[j, j]) < EPS:
            continue
        for i in range(j + 1, m):
            L[i, j] = U[i, j] / U[j, j]
            U[i, :] -= L[i, j] * U[j, :]
        U[j + 1:, j] = 0.0

    return L, U[:k, :], P
