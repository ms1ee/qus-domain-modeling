"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is unit lower triangular (m x m), U is upper trapezoidal (m x n),
    and P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    U = A
    L = np.zeros((m, m), dtype=float)
    P = np.eye(m, dtype=float)

    for j in range(min(m, n)):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
        pivot = U[j, j]
        if pivot == 0.0:
            continue
        for i in range(j + 1, m):
            L[i, j] = U[i, j] / pivot
            U[i, :] -= L[i, j] * U[j, :]
            U[i, j] = 0.0

    np.fill_diagonal(L, 1.0)
    return L, np.triu(U), P
