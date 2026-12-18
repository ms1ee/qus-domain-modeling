"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is unit lower-triangular (m x k), U is upper-triangular (k x n),
    P is a permutation matrix (m x m), where k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    m, n = A.shape
    k = min(m, n)
    W = A.copy()
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = W[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j:] -= np.outer(L[j + 1:, j], W[j, j:])
        W[j + 1:, j] = 0.0

    idx = np.arange(k)
    L[idx, idx] = 1.0
    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
