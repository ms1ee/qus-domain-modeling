"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Return (L, U, P) with P @ A = L @ U.

    L is unit lower triangular (m x k), U is upper triangular (k x n),
    P is the permutation matrix (m x m), where k = min(m, n).
    """
    M = np.array(A, dtype=float, copy=True)
    if M.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = M.shape
    k = min(m, n)
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(M[j:, j])))
        if p != j:
            M[[j, p], :] = M[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = M[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = M[j + 1:, j] / pivot
            M[j + 1:, j:] -= np.outer(L[j + 1:, j], M[j, j:])
        M[j + 1:, j] = 0.0

    idx = np.arange(k)
    L[idx, idx] = 1.0
    U = np.triu(M[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
