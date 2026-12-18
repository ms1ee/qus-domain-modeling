"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Returns (L, U, P) where L is unit lower triangular (m x m),
    U is upper echelon (m x n) and P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    U = A
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for k in range(min(m, n)):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]
            perm[[k, pivot]] = perm[[pivot, k]]
        if U[k, k] != 0.0:
            for i in range(k + 1, m):
                L[i, k] = U[i, k] / U[k, k]
                U[i, :] -= L[i, k] * U[k, :]
                U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m, dtype=float)[perm]
    return L, U, P
