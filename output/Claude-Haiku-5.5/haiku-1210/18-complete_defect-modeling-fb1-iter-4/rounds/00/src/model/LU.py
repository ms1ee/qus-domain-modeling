"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Factor A so that P @ A = L @ U.

    Returns (L, U, P):
      L: m x m unit lower-triangular matrix
      U: m x n upper-echelon matrix
      P: m x m permutation matrix
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    W = A.copy()
    L = np.zeros((m, m))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = W[j, j]
        if pivot != 0:
            for i in range(j + 1, m):
                factor = W[i, j] / pivot
                L[i, j] = factor
                W[i, j:] -= factor * W[j, j:]
                W[i, j] = 0.0

    np.fill_diagonal(L, 1.0)
    U = np.triu(W)

    P = np.zeros((m, m))
    P[np.arange(m), perm] = 1.0
    return L, U, P
