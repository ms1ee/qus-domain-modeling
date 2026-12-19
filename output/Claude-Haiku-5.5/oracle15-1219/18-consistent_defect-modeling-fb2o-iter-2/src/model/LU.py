"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Returns (L, U, P) where P is a permutation matrix, L is unit lower
    triangular (m x k) and U is upper triangular (k x n), k = min(m, n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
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
        if U[j, j] != 0.0:
            L[j + 1:, j] = U[j + 1:, j] / U[j, j]
            U[j + 1:, j:] -= np.outer(L[j + 1:, j], U[j, j:])
        U[j + 1:, j] = 0.0

    P = np.eye(m)[perm]
    return L, U[:k, :], P
